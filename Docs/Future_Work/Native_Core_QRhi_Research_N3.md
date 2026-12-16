# QRhi research for N3 (scene targets, meshes and buffers, compute)

## Summary

Research, read from Qt's own QRhi source at the v6.12.0 tag, that answers open questions for N3 (scene targets, meshes
and buffers, compute, transparency and post-processing, lifetime) and later for the N4 primitives (shadow maps, motion
blur, reflections, heightfields, shafts, topology). It collects open items in one place and holds lead rulings moved
from the plan. It is research with no product code.

## Index

- [Scope and status](#scope-and-status)
- [N3.1 scene targets](#n31-scene-targets)
- [N3.2 meshes and buffers](#n32-meshes-and-buffers)
- [N3.3 compute](#n33-compute)
- [Round 2](#round-2)
- [N3.4 transparency and post-processing](#n34-transparency-and-post-processing)
- [N3.6 lifetime](#n36-lifetime)
- [Round 3: N4 primitives](#round-3-n4-primitives)
- [N4.h shadow maps](#n4h-shadow-maps)
- [N4.i motion blur and trails](#n4i-motion-blur-and-trails)
- [N4.d planar reflections and probes](#n4d-planar-reflections-and-probes)
- [N4.e heightfields](#n4e-heightfields)
- [N4.k light shafts and N4.f fog](#n4k-light-shafts-and-n4f-fog)
- [Topology, lines and points](#topology-lines-and-points)
- [Open items in one place](#open-items-in-one-place)
- [Lead rulings moved from `Current_Plan.md` (12 Dec 2026)](#lead-rulings-moved-from-current_planmd-12-dec-2026)

## Scope and status

Prepared 15 Nov 2026. Research only; no product code. Answers come from Qt's own source at the tag `v6.12.0` (the
module's Qt), fetched from `code.qt.io/cgit/qt/qtbase.git/plain/src/gui/rhi/<file>?h=v6.12.0`. The local SDK cache
(`D:\Temp\Scratch\SRPSS\native_spike\qt\include`) and the venv's PySide6 hold only the 6.11.2 headers, no QRhi
`.cpp`, so the tag was read from code.qt.io. Line numbers are of that tag's files and can shift in a patch release:
search the named function when re-checking. Tags: `[SRC]` source read; `[DOC]` the doc comments inside that source;
`[DERIVED]` my reading, not a sentence Qt or Khronos wrote; UNSETTLED where source could not decide it.

Files: `qrhi.cpp` (front end and docs), `qrhi.h`, `qrhivulkan.cpp` (`VK`), `qrhigles2.cpp` (`GL`).

Note on D14: no `D14` exists in `Docs/` (main checkout or this worktree) as of this date, so nothing here is checked
against it. D5 (D5.3 stream ring, D5.6 rows 9 and 7) was read. Re-check this file against D14 when it lands.

---

## N3.1 scene targets

**Q1. Vulkan `supportedSampleCounts()`: colour only, or colour and depth?** Colour AND depth AND stencil.
`VK qrhivulkan.cpp:4952-4970`: it ANDs `framebufferColorSampleCounts`, `framebufferDepthSampleCounts` and
`framebufferStencilSampleCounts` for each of 1..64. OpenGL (`GL qrhigles2.cpp:1351-1358`, `947-948`) returns every
power of two up to one `GL_MAX_SAMPLES` (min 1; on ES 2.0 it assumes 4, `:955`), with no per-format query.
`QRhiImplementation::effectiveSampleCount` (`qrhi.cpp:9043-9075`) never fails: an unsupported request is rounded UP
to the next supported count, else down to the largest, and only logged on the `QRHI_LOG_INFO` category.

What this means for N3.x:
- One list serves colour and depth on Vulkan; a request of 8x on a 4x device silently yields 4x. The sampling-policy
  owner must read `supportedSampleCounts()` itself and record the count it actually got (the achieved count decides
  every resolve, memory figure and parity check), not trust the requested one.
- The Vulkan list is the framebuffer limit for non-integer colour formats. QRhi does not query the per-format limit
  for RGBA16F. UNSETTLED whether the HDR intermediate can ever be offered fewer counts than the list says;
  `vkGetPhysicalDeviceImageFormatProperties` for the HDR format on the machine settles it. On OpenGL the one
  `GL_MAX_SAMPLES` is a single number, so a 3D Detail tier set from it is a ceiling, not a per-format fact.

**Q2. OpenGL resolve of multisampled colour and depth, and the feature flags.**
Resolve is `glBlitFramebuffer`, recorded at `endPass`, never inside the pass (`GL qrhigles2.cpp:5094-5232`).
- Colour: for each colour attachment with a `resolveTexture`, `endPass` queues `BlitFromRenderbuffer` (MSAA
  renderbuffer source, `:5110-5135`) or `BlitFromTexture` (MSAA texture source, `:5139-5173`). The executor
  (`:4083-4160` for textures, the renderbuffer twin just above) generates two temporary FBOs, attaches source and
  destination, runs `glBlitFramebuffer(0,0,w,h -> 0,0,w,h, COLOR_BUFFER_BIT, GL_NEAREST)` (`:4075-4078`,
  `:4153-4156`, comment "Qt 5 used Nearest when resolving samples"), then deletes both FBOs (`:4080`, `:4158`). One
  FBO pair is created and destroyed per resolve per pass.
- Depth: `depthResolveTexture` takes the same path with `isDepthStencil = true`: the blit mask is
  `DEPTH_BUFFER_BIT | STENCIL_BUFFER_BIT` (`:4077`, `:4155`), source from the depth-stencil renderbuffer or the
  multisample depth texture (`:5177-5213`), `GL_NEAREST` (a depth blit must be nearest).
- GLES with `GL_EXT_multisampled_render_to_texture` (`caps.glesMultisampleRenderToTexture`, `:1204`): the resolve is
  implicit through `glFramebufferTexture2DMultisampleEXT` (`:6644-6670`, depth `:6709-6719`) and `endPass` records
  nothing. Not our path (desktop GL).
- Flags. GL `MultisampleTexture` = GL 3.0 or ES 3.1 (`:1076-1078`, `:1635`); `MultisampleRenderBuffer` =
  `FramebufferMultisample` and `FramebufferBlit` extensions (`:958-959`, `:1637`); `ResolveDepthStencil` = always
  true (`:1724-1725`). Vulkan: `MultisampleTexture` and `MultisampleRenderBuffer` always true (`VK :5526-5529`);
  `ResolveDepthStencil` = `caps.renderPass2KHR && caps.depthStencilResolveKHR` (`:5610-5611`). Vulkan resolves in the
  render pass (a second attachment set, `:2151-2218`), depth with `VK_RESOLVE_MODE_SAMPLE_ZERO_BIT` (`:1848`) (so the
  resolved depth is the sample-0 depth, not min or max).
- Doc rules (`qrhi.cpp:2876-2894`, `:5569-5574`): the resolve target must be a 2D texture or array with the same
  format as the depth texture; a set depthResolveTexture makes `DoNotStoreDepthStencilContents` irrelevant (behaves
  as if set: the MSAA depth is discarded and only the resolved depth survives). Vulkan code agrees
  (`storeDs` excludes the resolve case, `:8260`). Colour: `storeOp` is DONT_CARE when a resolve texture is set and
  `PreserveColorContents` is not (`:2101`).
- Qt says depth resolve is not universally available and designs must not assume it (`qrhi.cpp:1064-1076`, `2884-2888`).

What this means for N3.x:
- The core must test `ResolveDepthStencil` at run time. On Vulkan it is false unless our imported device enabled
  `VK_KHR_create_renderpass2` and `VK_KHR_depth_stencil_resolve` (the N06/N07 facts doc A5: for an imported device Qt
  assumes they are enabled and sets the flags true without checking, `qrhivulkan.cpp:945`), so our device creation
  must enable both or `setDepthResolveTexture` will hit a missing function.
- On both backends, a multisampled depth that must be sampled afterwards (Extruded Bubble's sampled depth) needs the
  resolve texture; the MSAA depth itself is not sampleable by QRhi shaders (D5.3 already treats per-sample reads as
  out of scope). Depth resolve gives sample 0 on Vulkan and the NEAREST blit result on GL; they are not guaranteed to
  be pixel-identical to each other at edges. Parity gates for MSAA depth must be tolerance-based. UNSETTLED
  whether a GL depth-only format (no stencil) tolerates the `DEPTH|STENCIL` blit mask: GL's blit rule is that a mask
  bit is ignored when neither framebuffer has that buffer, but I could not confirm that for QRhi's D16/D32F paths from
  source. Make the sampled depth a depth-stencil format (D24S8) on GL, or test D32F once.
- On GL the resolve costs two glGenFramebuffers/glDeleteFramebuffers per resolve per frame: count them in the
  per-frame budget for any MSAA pass that resolves colour and depth (4 FBO creations). A mode that does not need
  MSAA does not pay it.

**Q3. Depth reused across passes and render-target splits on Vulkan: does depth loaded after a pass need handling
like colour's rule C?** Probably yes for a depth TEXTURE with `PreserveDepthStencilContents`; UNSETTLED until
validation shows it. Source facts (`VK qrhivulkan.cpp`):
- Offscreen render passes have no external subpass dependency; the comment says barriers come from resource tracking
  (`:2258-2261`). Depth attachment: `loadOp = LOAD` and `initialLayout = DEPTH_STENCIL_ATTACHMENT_OPTIMAL` when
  `PreserveDepthStencilContents`, else `CLEAR` and `UNDEFINED` (`:2130-2140`).
- Before the pass, `recordTransitionPassResources` (`:5381-5441`) emits one image barrier per tracked texture:
  `oldLayout` = last tracked layout, `srcStage/srcAccess` = last use, `dstStage/dstAccess` from the new use. For a depth
  texture the new use is `TexDepthOutput`: layout `DEPTH_STENCIL_ATTACHMENT_OPTIMAL`, access
  `DEPTH_STENCIL_ATTACHMENT_WRITE` ONLY (no READ bit, `:5288-5289`), stage `LATE_FRAGMENT_TESTS` (`:5322-5323`). Tracked
  at `:3283-3289`. A write-to-write reuse always gets a barrier (`:5417-5420`, `:5371-5374`), a read-to-same-read does
  not.
- Sampling the depth later uses `TexSample`: `SHADER_READ_ONLY_OPTIMAL`, `SHADER_READ`, stage vertex/fragment
  (`:5257-5258`, descriptor layout `:3807`), so depth-written-then-sampled is a normal tracked transition
  (`LATE_FRAGMENT_TESTS`/DS write to fragment/SHADER_READ). Depth-resolve target: tracked as `TexDepthResolveOutput`
  with `COLOR_ATTACHMENT_WRITE` at `COLOR_ATTACHMENT_OUTPUT` stage but layout `DEPTH_STENCIL_ATTACHMENT_OPTIMAL`
  (`:5262`, `:5290-5293`, `:3290-3296`); its render-pass attachment is `UNDEFINED -> DS_ATTACHMENT_OPTIMAL`, always
  discarded on entry (`:2205-2215`).
- Depth RENDERBUFFERS are not tracked; Qt adds an explicit barrier for the write-after-write hazard
  (`depthStencilExplicitBarrier`, `:3272-3282`). They keep nothing across passes anyway.
- [DERIVED] A `LOAD` of depth is a read of the attachment at the start of the pass. Vulkan's rule for load ops is, as I
  recall it, `DEPTH_STENCIL_ATTACHMENT_READ` in `EARLY_FRAGMENT_TESTS` (a CLEAR is a WRITE there). I could not confirm
  the stage and access wording from docs.vulkan.org within this task (the fetch truncated the render pass chapter).
  Qt's barrier above makes the data visible to `LATE_FRAGMENT_TESTS` with WRITE only, so the early-stage read of a
  preserved depth image is not in its second scope. This is the same class as finding C for colour in
  `Native_Core_N06_N07_Qt_Facts.md` section I (colour: `toVkAccess(TexColorOutput)` has no READ bit, so a `LOAD` after
  a prior use raises `SYNC-HAZARD-READ-AFTER-WRITE`). I did not see Qt emit a depth equivalent, and I did not run
  validation. What settles it: one hidden-host run with synchronization validation, depth texture
  `PreserveDepthStencilContents`, two passes in one frame on the same depth texture.

What this means for N3.x:
- Treat depth like colour. Either avoid `PreserveDepthStencilContents` (render the depth once per frame in one pass;
  the Extruded Bubble scene has one scene pass), or prime/transition the depth texture ourselves in `beginExternal`
  with a barrier whose second scope includes `EARLY_FRAGMENT_TESTS` and `DEPTH_STENCIL_ATTACHMENT_READ|WRITE`, then
  `setNativeLayout` (the harness's `primeColorTargetForLoad` pattern). Decide by the validation run, not by assumption.
- A depth texture needs `QRhiTexture` flags `RenderTarget` plus sampled use; its tracked layout flips between
  `DEPTH_STENCIL_ATTACHMENT_OPTIMAL` and `SHADER_READ_ONLY_OPTIMAL` for free through the tracker. Never sample the
  depth texture inside a pass that also renders to it (a feedback loop; QRhi does not forbid it).
- Splitting one scene into two passes on the same target (for example a depth pre-pass, or OIT after opaque) means the
  second pass uses `PreserveColorContents` and `PreserveDepthStencilContents` on a SECOND `QRhiTextureRenderTarget`
  with its own render-pass descriptor (`QRhiRenderPassDescriptor` compatibility). Colour rule C already applies to it.
- On GL none of this exists: FBO attachments and sampling need no barrier (`BarriersForPass` only emits
  `glMemoryBarrier` for shader-written resources, `GL qrhigles2.cpp:4174-4202`). A depth that works on GL can still
  fail on Vulkan; the validated Vulkan run is the gate.

---

## N3.2 meshes and buffers

**Q4. Dynamic uniform buffers with dynamic offsets.**
Vulkan: `QRhiShaderResourceBinding::uniformBufferWithDynamicOffset` becomes `VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC`
(`qrhivulkan.cpp:3776-3777`). Alignment is `minUniformBufferOffsetAlignment` (`:979`, `ubufAlignment()` `:5462-5465`,
"typically 256"); an asserted precondition, not a runtime check (`:3787`). Offsets are passed per
`setShaderResources(srb, count, {binding, offset}...)` and bound with `vkCmdBindDescriptorSets` and the dynamic offset
array in binding-number order, missing bindings defaulting to 0 (`:6159-6193`, executed `:5095-5106`). An srb with any
dynamic-offset binding is REBOUND on every `setShaderResources` call (`:6153-6154`: "dynamic offsets always need a
bind"). The descriptor pool reserves `QVK_UNIFORM_BUFFERS_PER_POOL` = 256 dynamic uniform descriptors per pool and 128
sets (`:1292-1307`, `qrhivulkan_p.h:32-33`). `maxDescriptorSetUniformBuffersDynamic` is never queried or enforced
(search finds no use); the Vulkan specification's minimum for it is 8, as I recall it (not confirmed from a fetched
page). `QRhi::MaxUniformBufferRange` reports `maxUniformBufferRange` (`:5662-5663`). `NonDynamicUniformBuffers` is true
(`:5540`).

OpenGL has no real uniform buffers. `GL ubufAlignment()` returns 1 (`qrhigles2.cpp:1377-1382`). A `UniformBuffer`
`QRhiBuffer` is a CPU `QByteArray` (`:5908-5915`; combining UniformBuffer with any other usage fails,
"multiple usages specified, this is not supported by the OpenGL backend"). Updates are `memcpy` into that array
(`:2845-2846`). `BindShaderResources` reads `data + viewOffset` and calls `glUniform*` for each uniform in the
pipeline's reflected uniform list (`:4576-4850`); the dynamic offset only changes `viewOffset` (`:4578-4583`).
Offsets are limited to `MAX_DYNAMIC_OFFSET_COUNT` = 8 per bind call (`qrhigles2_p.h:315`, warning at `:2154-2157`) and
an srb with dynamic offsets re-issues its uniforms every bind (`:2129`). `MaxUniformBufferRange` is
`maxUniformVectors * 16` (`:1777-1778`). Storage buffers (any backend) have no dynamic offset: a fixed `offset,size`
at binding time (`qrhi.h:490-495`, GL `glBindBufferRange` `:4912-4916`).

What this means for N3.x:
- A "ring slot" on a uniform buffer is a dynamic offset into ONE Dynamic uniform buffer, with the stride rounded up
  to `rhi->ubufAlignment()` (use `QRhi::ubufAligned`). The same code works on both backends; on GL the alignment is 1
  so a Vulkan-aligned stride only wastes CPU memory.
- On GL a dynamic uniform "buffer" costs `glUniform*` calls per bind, proportional to the number of uniforms in the
  block, not a buffer bind. Many small draws with per-draw dynamic offsets are cheap on Vulkan and call-heavy on GL;
  keep per-draw uniform blocks small, and prefer per-instance data in a vertex buffer or storage buffer.
- Keep a binding's dynamic-offset count at or below 8 per draw (GL hard cap; Vulkan's spec minimum limit is 8 as I
  recall it, which this core does not confirm at run time). One dynamic uniform binding per pass-level block is fine.
- A uniform buffer cannot double as a storage or vertex buffer on GL. Anything shared with compute is a
  `StorageBuffer` (Q7), never a `UniformBuffer`.
- UNSETTLED: the actual `maxDescriptorSetUniformBuffersDynamic` of the RTX 4090 and of other drivers. Log it once from
  the physical-device properties at device creation; QRhi will not warn.

**Q5. Instancing, per-instance inputs, `ShaderDrawParameters`, indirect draws.**
- Instancing: `QRhi::Instancing` true on Vulkan (`VK :5534`), GL 3.3+ or ES 3.0 (`GL :1026-1029`, `:1643`).
  `QRhiVertexInputBinding(stride, PerInstance, stepRate)` (`qrhi.cpp:1643-1662`): a step rate other than 1 requires
  `QRhi::CustomInstanceStepRate`: Vulkan only with `VK_EXT_vertex_attribute_divisor` (`VK :5536-5537`; for an imported
  device Qt assumes it is enabled, `:943`), GL always false (`GL :1645-1646`).
- `BaseVertex`: Vulkan true, GL 3.2+ (`GL :1031`). `BaseInstance` (`firstInstance`): Vulkan true, GL ALWAYS false,
  "all versions of OpenGL" (`GL :1667-1673`, doc `qrhi.cpp:840-849`): on GL the `firstInstance` argument is ignored and
  the instance ID starts at 0. `InstanceIndexIncludesBaseInstance`: Vulkan true, GL false (`GL :1735-1736`,
  `VK :5620`).
- `ShaderDrawParameters` (`gl_BaseInstance`, `gl_BaseVertex`, `gl_DrawID`), new in 6.12 (`qrhi.cpp:1150-1153`): Vulkan
  reports the physical device's `shaderDrawParameters` feature (1.1/1.2 feature structs, `VK :997-1009`, `:5628-5629`);
  GL: GL 4.6 or `GL_ARB_shader_draw_parameters`, never on ES (`GL :1276-1281`, `:1743-1744`).
- Indirect draws ARE in 6.12 QRhi: `QRhiCommandBuffer::drawIndirect` / `drawIndexedIndirect(indirectBuffer, offset,
  drawCount, stride)` (`qrhi.cpp:10715-10790`, `\since 6.12`), buffers of usage `QRhiBuffer::IndirectBuffer`
  (`qrhi.cpp:4019-4026`), command structs `QRhiIndirectDrawCommand` (16 bytes) and `QRhiIndexedIndirectDrawCommand`
  (20 bytes) (`qrhi.h:1705-1724`). Feature `QRhi::DrawIndirect`: Vulkan always true (`VK :5624-5625`), GL desktop 4.0+
  or `GL_ARB_draw_indirect` (`GL :1238-1243`). `QRhi::DrawIndirectMulti` (a `drawCount` above 1 in one native call):
  Vulkan = the device's `multiDrawIndirect` feature (`VK :995`), GL 4.3+ or `ARB/EXT_multi_draw_indirect` with the
  entry points resolved (`GL :1245-1274`). Without it QRhi loops one draw per command on the CPU (`VK :6540-6551`,
  GL `:3705-3711`). `IndirectBuffer` may be combined with `StorageBuffer` (compute writes the commands). It is
  Static or Immutable only for use with `StorageBuffer`. Offset and stride must be multiples of 4; `drawCount > 1`
  is native only "if stride is the default".
- Qt never queries or enables the Vulkan `drawIndirectFirstInstance` feature (search finds none), yet
  `QRhiIndirectDrawCommand::firstInstance` is passed through; on Vulkan a non-zero value in an indirect command is
  invalid unless that feature is enabled on the device.

What this means for N3.x:
- Instanced quads are portable: use a PerInstance vertex binding with step rate 1. Do not use a step rate other than 1
  (GL cannot, and an imported Vulkan device must have enabled the divisor extension).
- Never rely on `firstInstance` for per-batch instance offsets: on GL it is ignored. Offset the instance data (a buffer
  offset in `setVertexInput`) or add an offset uniform instead.
- `gl_DrawID`, `gl_BaseInstance`, `gl_BaseVertex` in shaders: gate every use on `QRhi::ShaderDrawParameters` and ship
  a variant without them (desktop GL below 4.6 without the extension lacks them). UNSETTLED: whether `qsb` compiles
  these built-ins to our GLSL target correctly; one compile test settles it.
- Indirect draws: use `drawIndexedIndirect` where `DrawIndirect` is reported; use `DrawIndirectMulti` to decide
  whether one call draws many (if false, QRhi loops, so no gain from "many draws in one buffer"). Our imported Vulkan
  device must enable `multiDrawIndirect` AND `drawIndirectFirstInstance` (D6 rule: the device enables what Qt's would)
  or QRhi's flag and the legal use diverge. `firstInstance` in an indirect command should stay 0 on GL < 4.2
  (not confirmed from source: UNSETTLED; keep it 0 everywhere).

**Q6. `QRhiBuffer::Dynamic` mapping and the cost D5.3's pair must beat.**
Vulkan: `Dynamic` = TWO buffers, one per frame slot (`QVK_FRAMES_IN_FLIGHT = 2`, `qrhivulkan_p.h:30`), each
`VMA_MEMORY_USAGE_CPU_TO_GPU` created with `VMA_ALLOCATION_CREATE_MAPPED_BIT` (persistently mapped; not on macOS)
(`qrhivulkan.cpp:7271-7283`, `:7291-7300`). So the buffers are host-visible memory (on a discrete GPU, system memory or
the 256 MB BAR window; VMA picks). A non-Dynamic buffer is GPU-only with a staging buffer and a GPU copy
(`:7280-7283`, `:4283-4320`). `Dynamic` cannot combine with `StorageBuffer` on Vulkan ("StorageBuffer cannot be
combined with Dynamic", `:7257-7260`). Update paths:
1. `QRhiResourceUpdateBatch::updateDynamicBuffer`: stores a copy of the data (a QByteArray in the batch) and queues a
   `pendingDynamicUpdates` entry on BOTH slots (`:4275-4282`). When the buffer is next used in a frame of that slot
   (setShaderResources, setVertexInput, draws), `executeBufferHostWritesForSlot` `memcpy`s each pending update into
   that slot's mapped memory and flushes (`:4765-4795`, `:5975-5976`, `:6223-6224`). The same bytes are therefore
   copied once into the batch, then once per slot (twice in total, in two consecutive frames).
2. The fast path `beginFullDynamicBufferUpdateForCurrentFrame` / `endFull...` / `fullDynamicBufferUpdateForCurrentFrame`
   (`qrhi.h:898-900`, `VK :7331-7359`): map the current slot, write directly, flush. No batch copy, one write per
   frame, but "unexpected results when combined with batch updates" (Qt's comment `:7333-7337`) and the whole buffer
   changes each frame.
OpenGL: `Dynamic` = ONE `GL_DYNAMIC_DRAW` buffer, no per-frame copies (`GL :5930`; UniformBuffer usage is a CPU array,
`:5908-5915`). A batch update retains a copy of the data and issues `glBufferSubData` at command execution
(`:2842-2856`, `:3806-3810`, `retainBufferData`), preceded by a barrier if the buffer was shader-written
(`trackedBufferBarrier`, `:2848`). The fast path is `glMapBufferRange(WRITE | INVALIDATE_BUFFER)` plus `glUnmapBuffer`
when `MapBufferRange` exists, else a CPU array and `glBufferSubData` (`:5949-5977`), or `glBufferSubData` directly
(`:5979-5989`). OpenGL's "persistent" mapping (`GL_MAP_PERSISTENT_BIT`) is not used anywhere in QRhi.

Cost model D5.3's pair has to beat: on Vulkan, per dynamic buffer and per frame, one (batch) or zero (fast path) host
copy into the batch, plus one memcpy and one `vmaFlushAllocation` into already-mapped host-visible memory. The mapping
cost is already zero (persistent). The only things a persistently mapped pair can remove are the batch copy and the
second slot's duplicate write, and the flush on coherent memory. On GL the baseline is `glBufferSubData` (driver
copy into the buffer, possibly a stall/orphan) or an invalidating `glMapBufferRange` per update. A persistent-mapped
GL buffer (`GL_MAP_PERSISTENT_BIT | COHERENT`, triple-buffered) removes a driver copy and the retained batch copy.

What this means for N3.x:
- On Vulkan, QRhi's Dynamic is already "host-visible, persistently mapped, double-buffered". D8 row 8's pair can only
  win on the batch copy, the double write and `vmaFlushAllocation` (a no-op on coherent memory, but QRhi calls it).
  Measure those (the fast path first) before building anything: the fast path already removes the batch copy.
- On GL the pair is a real difference (`glBufferSubData` against persistent mapping). The measurement must be done on
  the OpenGL backend with the fast path as the baseline, not the batch path.
- A Dynamic buffer holds 2 copies of its size (Vulkan): D5.3's ring sizes are doubled in memory under QRhi; the pair
  at one copy per frame in flight is the same 2 copies, so memory is not a differentiator at 2 frames in flight.
- A `Dynamic` buffer cannot be a compute storage buffer (Vulkan). Compute-fed data (Q7) is Static, GPU-resident.
  UNSETTLED: nothing here measures bandwidth; D5.3's 0.05 ms threshold needs the product's ring sizes.

---

## N3.3 compute

**Q7. Storage buffers shared by compute and draws; barriers from binding access types; read-after-write inside one
pass; OpenGL's compute support and barriers.**
Support: `QRhi::Compute` = Vulkan: the graphics queue's family has `VK_QUEUE_COMPUTE_BIT` (`VK :976`, `:5550-5551`);
GL: desktop 4.3+ or ES 3.1 (`GL :1033-1036`, `:1659-1660`). GL caps (`maxThreadsPerThreadGroup`, group limits)
come from `GL_MAX_COMPUTE_*` (`:1038-1048`). Binding types `bufferLoad`, `bufferStore`, `bufferLoadStore` need
`StorageBuffer` usage, Static or Immutable only (`qrhi.cpp:4011-4017`, `VK :7257`). `IndirectBuffer`, `VertexBuffer`
and `IndexBuffer` can be added to the same buffer for compute-generated draw data (`qrhi.cpp:4019-4026`). The compute
pass: `beginComputePass` ... `setComputePipeline`, `setShaderResources`, `dispatch` ... `endComputePass`.

Vulkan barriers are derived from the tracked access on each binding (`VK qrhivulkan.cpp`):
- Per pass: `beginPass`/`beginComputePass` enqueue a tracker (`:3525`), every binding use registers an access
  (`:5969-6118`: UniformBuffer -> `UNIFORM_READ`; bufferLoad -> `SHADER_READ`; bufferStore -> `SHADER_WRITE`;
  bufferLoadStore -> both, `toVkAccess` `:5196-5218`; vertex buffer -> `VERTEX_ATTRIBUTE_READ`/`VERTEX_INPUT`;
  index; indirect -> `INDIRECT_COMMAND_READ`/`DRAW_INDIRECT`, `:6244-6246`, `:6513-6515`; stage from the binding's
  stage flags, earliest of vertex/tess/fragment/compute/geometry, `qrhi.cpp:12179-12196`). At the start of the NEXT
  pass `recordTransitionPassResources` emits one `VkBufferMemoryBarrier` per tracked buffer from its last state to
  its first use in that pass (`:5386-5409`; skipped if the state has not changed and the new access is a read,
  `:5393-5396`). So compute write -> later draw (vertex input, fragment `bufferLoad`, indirect) is covered across the
  pass boundary, with the right destination stage and access, as long as the use is declared through QRhi (a binding,
  `setVertexInput`, or `drawIndirect`).
- Inside one compute pass, dispatch-to-dispatch hazards: `dispatch()` keeps a `writtenResources` set (`:3600-3686`).
  A resource written in an earlier dispatch of the pass and touched again by this dispatch gets a
  `VkBufferMemoryBarrier`/image barrier `COMPUTE -> COMPUTE`, `SHADER_WRITE -> (this dispatch's SHADER_READ and/or
  WRITE)` before the dispatch (`:3645-3709`). So read-after-write and write-after-write between two dispatches
  in one compute pass ARE handled. A resource that was written and is only read now is removed from the set (that
  barrier covered it). In addition `setShaderResources` adds a `SHADER_READ|WRITE` memory barrier when a binding
  was registered with a store access earlier in the same pass (`:6055-6064`, `:6098-6107`, `:6125-6145`).
- Gaps. (a) The barrier is keyed on SHADER_WRITE, so write-after-READ (dispatch N reads, dispatch N+1 writes the
  same buffer) gets no barrier: the second write is a "new" write (`isNew`, `:3596-3597`, `:3648`). (b) Registering one
  buffer with different access types in one pass makes the pass tracker print "used with different accesses within
  the same pass, this is not allowed" and ignore the later one (`qrhi.cpp:12111-12116`; textures merge only
  load/store pairs, `:12156-12163`). (c) Buffer barriers use `VK_WHOLE_SIZE`: no sub-range tracking. (d) Dynamic
  buffers cannot be storage buffers.
- `DoNotTrackResourcesForCompute` pass flag exists (`qrhi.h:1735-1736`, doc `qrhi.cpp:8526`); it is read by GL
  (`GL :5088`), and its effect is only to skip tracking for passes that do not use compute.

OpenGL (`GL qrhigles2.cpp`): `beginPass` and `beginComputePass` enqueue `BarriersForPass` (`:5062`, `:5251`). When
that command runs it issues `glMemoryBarrier(buffer set)` for any tracked buffer whose last access was a write
(storage write, update), and `glMemoryBarrier(texture set)` for any such texture; because it cannot know which kind
of write came before, it sets ALL bits of the class: buffers `VERTEX_ATTRIB_ARRAY | ELEMENT_ARRAY | UNIFORM |
BUFFER_UPDATE | SHADER_STORAGE | COMMAND` (`:2623-2631`), textures `TEXTURE_FETCH | SHADER_IMAGE_ACCESS | PIXEL_BUFFER |
TEXTURE_UPDATE | FRAMEBUFFER` (`:2633-2640`, `:4174-4202`). Inside a compute pass `dispatch()` runs the same
`writtenResources` logic and emits `glMemoryBarrier(GL_SHADER_STORAGE_BARRIER_BIT)` (buffers) or
`GL_SHADER_IMAGE_ACCESS_BARRIER_BIT` (images) before a dispatch that touches an earlier-dispatch write (`:5312-5379`).
`beginExternal` while a compute pass has written resources emits `glMemoryBarrier(GL_ALL_BARRIER_BITS)`
(`:2415-2421`). Storage buffers bind with `glBindBufferBase/Range` at SRB bind time (`:4912-4916`); there is no dynamic
offset. The same write-after-read gap applies.

What this means for N3.x:
- Declare every use through QRhi: bind compute-written buffers with `bufferStore`/`bufferLoadStore` in the compute
  pass, and use them in the draw as `setVertexInput` (usage `StorageBuffer | VertexBuffer`), `bufferLoad` in the
  vertex or fragment stage, or `drawIndirect` (usage `StorageBuffer | IndirectBuffer`). Then the pass-boundary barriers
  on Vulkan and the `glMemoryBarrier` calls on GL come for free. Never reach the buffer by a raw handle without a
  matching QRhi declaration, or the tracker never sees the write.
- Write all dispatches of one compute step in ONE compute pass only when each buffer is used with a single access
  type per pass; a ping-pong needs two buffers, or two passes. A "write, read, write the same buffer" sequence in one
  pass has no write-after-read barrier: use two buffers or split the pass.
- Compute buffers are Static or Immutable and GPU-resident, so CPU data enters through staging
  (`uploadStaticBuffer` through a batch). Per-frame CPU-written data for compute is a Dynamic buffer read by a
  non-storage path, or a Static buffer re-uploaded (Vulkan staging copy, GL `glBufferSubData` with a barrier).
- GL pays a barrier per pass boundary for every shader-written resource used by the next pass; it is a full class-wide
  barrier, so avoid interleaving many compute and draw passes per frame on the OpenGL backend (batch compute, then
  draw).
- Vulkan compute needs the queue family compute bit: with our own device (D6) the graphics queue family must be a
  graphics+compute family (true for NVIDIA's universal family). `QRhi::Compute` false means N3.3 is absent on that
  device; the product must degrade by feature flag, never by assumption.
- SETTLED (N3.3, 15 Nov 2026; "Open items" Q7): the pass-boundary barriers are correct when the last user was a draw
  reading the buffer and the next pass writes it in compute (write-after-read across passes), clean under validation
  with shader-access checks on.

---

## Round 2

Same sources (Qt 6.12.0 tag; `qtdeclarative` files for Qt Quick: `qsgrhisupport.cpp` `QSGR`, `qsgthreadedrenderloop.cpp`
`TRL`, `qquickwindow.cpp`, `qquickgraphicsconfiguration.cpp`, `qsgdefaultrendercontext.cpp`) and the same tags and
marks. Sections 8 to 12 continue the numbering of the question list.

## N3.4 transparency and post-processing

**Section 8. Weighted-blended OIT on QRhi: per-attachment blending, mixed-format MRT, blend factors and ops.**
- Per-attachment blend state exists: `QRhiGraphicsPipeline::setTargetBlends`, one `TargetBlend` per colour attachment
  (`qrhi.cpp:7240-7251`: "there needs to be a TargetBlend structure per render target"). Each carries `enable`,
  `colorWrite`, `srcColor/dstColor/opColor`, `srcAlpha/dstAlpha/opAlpha` (`qrhi.cpp:7069-7114`).
- Feature `QRhi::PerRenderTargetBlending` (since 6.9; `qrhi.cpp:1110-1114`). Vulkan: always true
  (`VK qrhivulkan.cpp:5617-5619`); the pipeline fills one `VkPipelineColorBlendAttachmentState` per `TargetBlend`
  (`:8920-8943`). Qt never checks or enables the device feature `independentBlend`, which Vulkan requires when
  attachments differ (search finds no use): a Qt-created device enables all features, an imported device (D6) must.
  OpenGL: true on desktop GL 4.0+ and ES 3.2+ (`GL qrhigles2.cpp:1223-1226`, `:1731-1732`); applied with `glColorMaski`,
  `glBlendFuncSeparatei`, `glBlendEquationSeparatei` per draw buffer (`:4269-4317`). When the flag is false, OpenGL
  applies ONLY the first `TargetBlend` to every draw buffer (`:4279-4313`: `break` after buffer 0, plain
  `glBlendFuncSeparate`).
- Blend factors: Zero, One, Src/OneMinusSrc Color and Alpha, Dst/OneMinusDst Color and Alpha, Constant/OneMinusConstant
  Color and Alpha, SrcAlphaSaturate, and the four `Src1*` (dual-source) factors (`qrhi.cpp:6987-7010`). Ops: Add,
  Subtract, ReverseSubtract, Min, Max (`:7012-7021`). Vulkan maps all of them (`VK :7001-7039`; `Src1*` need the
  device feature `dualSrcBlend`, not checked or enabled by QRhi). OpenGL maps all but the four `Src1*` factors, which
  warn "Unsupported blend factor" and become `GL_ZERO` (`GL :3057-3099`). No logic ops, no advanced blend.
- MRT with mixed formats: the limit is `QRhi::MaxColorAttachments` (GL `maxDrawBuffers` `:1757-1758`; Vulkan
  `maxColorAttachments` `VK :5642-5643`). A `QRhiTextureRenderTarget` takes one `QRhiColorAttachment` per target, each
  with its own texture, so RGBA16F plus R16F/R8 in one target is expressed directly. Texture format support:
  RGBA16F, R16F need `floatFormats` (GL 3.0+/ES 3.0, `GL :994`, `:1614-1620`); `R8` needs `TextureRGFormats`
  (`caps.r8Format`, `:981`, `:1605`). Vulkan's `isTextureFormatSupported` only tests that the format can be sampled
  (`VK :5517-5520`): QRhi never asks whether the format is colour-attachment-blendable.
- Clears: `beginPass` takes ONE `colorClearValue`, written into every colour attachment's clear value (`VK :3445-3458`,
  GL: one `glClearColor` then a clear of the draw buffers, `GL :5080-5083`). There is no per-attachment clear value.

What this means for N3.x:
- WBOIT (accumulation RGBA16F with `One,One,Add` for colour and alpha; revealage R16F or R8 with
  `Zero,OneMinusSrcColor,Add`, which uses only factors both backends have) is expressible on both backends with
  `PerRenderTargetBlending` true. Gate the OIT stage on that flag: on a GL below 4.0 only one blend state applies
  to all attachments and WBOIT is off.
- The two attachments need different clears (accumulation 0, revealage 1). With one clear value for all, store the
  revealage inverted instead (clear 0, blend `One,One,Add` of coverage, resolve with `1 - r`), or clear it with a
  fullscreen draw. Decide in the OIT design; this is a QRhi limit, not a backend one.
- Do not use `Src1*` factors: GL has none.
- SETTLED by N3.4 (below): that RGBA16F, R16F and R8 are blendable colour attachments on every device. QRhi does not
  check. Vulkan guarantees blend support for the common 16-bit-float and 8-bit-UNORM colour formats by specification
  (from the Vulkan format-requirements tables; not fetched here); GL 3.0+ makes float colour buffers renderable and
  blendable. A one-time device probe (`vkGetPhysicalDeviceFormatProperties` blend bit) settles it.
- The WBOIT transparent pass needs the OPAQUE pass's depth as a loaded, depth-test-only attachment. QRhi has no
  read-only depth attachment, so this is a `PreserveDepthStencilContents` load on the same depth texture: the
  depth-load hazard of section Q3 applies to the OIT stage.

**Section 9. Bloom and HDR chains: a render target per mip level, sampling one level while rendering another.**
- Rendering to a non-base level: `QRhiColorAttachment::setLevel` (`qrhi.cpp:2474`, example `:2639`), feature
  `RenderToNonBaseMipLevel` (`qrhi.cpp:872-876`): Vulkan always true (`VK :5568`); GL true on desktop, ES 3.0+
  (`GL :1066-1069`, `:1682-1683`). Vulkan creates a one-level image view per attachment (`VK :8315-8316`).
- QRhi tracks usage per TEXTURE, not per subresource: one `UsageState` {layout, access, stage} per `QVkTexture`
  (`VK :5367-5379`) and its barriers cover `baseMipLevel 0`, `VK_REMAINING_MIP_LEVELS` (`:5424-5425`). A sampled
  binding uses the whole-image view (`levelCount = mipLevelCount`, `VK :7647`) with `SHADER_READ_ONLY_OPTIMAL`
  (`:3807`).
- Consequence: a pass that renders to level N of texture T and samples level N-1 of the same T registers T both as
  `TexColorOutput` and `TexSample` in one pass. The pass tracker rejects that: "Texture used with different accesses
  within the same pass, this is not allowed" (`qrhi.cpp:12151-12164`; only load/store image pairs merge). [DERIVED] The
  Vulkan image would also have to be in `COLOR_ATTACHMENT_OPTIMAL` and `SHADER_READ_ONLY_OPTIMAL` at once; QRhi
  holds one layout per image. So QRhi cannot do "write level N while reading level N-1" in one texture on Vulkan.
- A sampler cannot pick one level: QRhi samplers carry `mipmapMode` and filters but no LOD range
  (`VK :7881`: `maxLod = 1000` with mipmaps, `0.25` without); `QRhiSampler::mipmapMode = None` samples level 0 only.
  A shader picks a level with `textureLod` or `texelFetch(tex, ivec2, lod)` (`QRhi::TexelFetch`: Vulkan true,
  GL 3.0+ `GL :1680-1681`, `:1071`).
- OpenGL: sequential passes are legal; the FBO attaches `glFramebufferTexture2D(..., level)` (`GL :6655-6656`). QRhi
  never sets `GL_TEXTURE_BASE_LEVEL`/`MAX_LEVEL` (search finds none in `qrhigles2.cpp`), so a mip-filtered sampler
  covers all levels while one level is attached: [DERIVED] a rendering feedback loop by GL's definition, which is
  undefined behaviour. With a non-mipmapped sampler only level 0 is sampled. UNSETTLED: driver behaviour on the
  RTX 4090 for sampling level N-1 while attached to N; it may work and still be undefined.
- Barriers between sequential passes: the tracker emits one image barrier per texture per pass start
  (`VK :5381-5441`): for a texture that was `ColorOutput` in the last pass and is `TexSample` now, colour-output write
  to fragment-shader read plus the layout change for the WHOLE image. Writing a different level of an image that was
  just sampled forces the whole image back to `COLOR_ATTACHMENT_OPTIMAL`, preserving contents (the old layout is
  tracked, so no discard).
- `QRhiResourceUpdateBatch::generateMips` (Vulkan: a `vkCmdBlitImage` chain with `VK_FILTER_LINEAR` per level, with
  per-level `subresourceBarrier`s, restoring the original layout, `VK :4669-4740`, `:4028-4050`; GL: `glGenerateMipmap`
  `GL :4161-4164`) needs `UsedWithGenerateMips`, runs outside a render pass, and is a 2x2 box-like filter.

What this means for N3.x:
- Build the bloom pyramid as one TEXTURE PER LEVEL (or two ping-pong textures) with each level a normal single-level
  render target and a plain sampled binding. This is portable, has no feedback-loop risk, and QRhi tracks each
  texture separately. A single mipped texture with per-level targets works only when each pass reads from a different
  texture than it writes, which defeats the point.
- Use `generateMips` for a plain box downsample chain if its filter is acceptable (it is linear 2x2 blits, not a
  13-tap bloom filter); a quality downsample needs the per-level-texture form.
- Do not count on `textureLod` into a texture while that texture is a render target on GL.
- Layout and barriers are QRhi's for the chain: each pass start emits one whole-image barrier per texture; a chain of
  K levels in separate textures costs K barriers, no more.

**Settled by N3.4 (D17, proved on the GitHub build 4c0ee9b7, 15 Nov 2026; `post_stage_check.py`).**
- Section 8, blendability: the core reads `VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT` for RGBA8, RGBA16F, RGBA32F,
  R16F and R32F once per device it creates (`vulkan_device_facts`' `color_attachment_blend`); the RTX 4090 reports all.
  `independentBlend` and `sampleRateShading` are read from the device the core enables (D6) and gate the stage; QRhi's
  `PerRenderTargetBlending` is true on Vulkan whatever the device, so N3.1's check of differing attachment states reads
  the core's facts too. A device made without `independentBlend` with the gate bypassed draws pipelines the layer
  reports (`VUID-VkPipelineColorBlendStateCreateInfo-pAttachments-00605`).
- Section 8, the clears: the transparency target is cleared by rule B's draw (a value per attachment), coverage stored
  inverted for half-float precision (D17 choice B); the stored coverage equals the textbook revealage's complement
  within 0.56 ulp on the harness's stack.
- Section 8, the depth load: the transparency run's load of the borrowed depth after the capture sampled it is the Q3
  hazard (READ_AFTER_WRITE on depth attachment 3 with the prime skipped); `primeDepthForLoad` removes it.
- Section 9: the bloom chain is one texture a level (the "same texture" control: the layer's layout errors
  `VUID-vkCmdDraw-imageLayout-00344` and its barrier errors). `generateMips` is admitted for the defocus layer alone:
  OpenGL's equals Python's `glGenerateTextureMipmap` at every level; Vulkan's linear blit equals it wherever a level
  halves an even size and differs on a level made from an odd size (the read level is capped there). Qt 6.12.0's pass
  tracker keeps the earlier of two shader stages that read one texture in one pass (the defocus gather and sprites), so
  the next barrier on it leaves the later stage's reads out of its first scope (WRITE_AFTER_READ at a readback's
  transition); the core chains them after that pass (`targets.h` `chainShaderReads`).
- Section 9, the GL feedback loop on a sampled level: not exercised (no pass samples a texture it renders into).

---

## N3.6 lifetime

**Section 10. Pipeline cache: format, validity, what Qt Quick stores, whether the core can share it.**
- API: `QRhi::pipelineCacheData()` / `setPipelineCacheData()` (`qrhi.cpp:11304-11390`), feature
  `PipelineCacheDataLoadSave` (Vulkan true; GL `caps.programBinary` = GL 4.1+/ES 3.0 with the binary-format query,
  `GL :1082-1091`, `:1690-1691`). `pipelineCacheData()` returns empty unless the `QRhi::EnablePipelineCacheDataSave`
  create flag was set (`qrhi.cpp:677-696`, `VK :5757`). `releaseCachedResources()` may clear what was collected.
  The blob is for the Qt version and backend, and "QRhi takes care of adding the appropriate header and safeguards"
  (`qrhi.cpp:11322-11328`); a mismatch is ignored with a debug print only (category `qt.rhi.general`).
- Vulkan format (`VK :5740-5862`): a 32-byte header {`rhiId` (Qt version and backend), pointer size, `driverVersion`,
  `vendorID`, `deviceID`, `dataSize`, UUID size, reserved}, then the 16-byte `pipelineCacheUUID`, then the raw
  `vkGetPipelineCacheData` bytes. `setPipelineCacheData` rejects on any mismatch of Qt version/backend, architecture,
  driver version, vendor, device or pipeline cache UUID, or a short blob; on success it destroys the current
  `VkPipelineCache` and creates a new one with the data as initial data (`:5851-5861`). One `VkPipelineCache` per QRhi
  (created at the first pipeline, `ensurePipelineCache`, `VK :3733-3748`).
- OpenGL format (`GL :1838-1958`): a 256-byte header {`rhiId`, pointer size, binary count, data size, 240-byte renderer
  string}, then, per program, {key length, key, binary length, binary, binary format}. The key is a hash of the shader
  source plus the vertex input names and locations (`:5764-5805`). Load checks Qt version/backend, architecture, and
  `strncmp` of the renderer/version string; the driver's own `glProgramBinary` and link status are the final check, and
  a failure falls back to a normal compile (`:5810-5828`). A program binary is also stored in Qt's older OpenGL disk
  cache when the pipeline-cache flag is NOT set (`:7032-7040`, `:7154-7161`, `lcOpenGLProgramDiskCache`).
- What Qt Quick stores (`QSGR qsgrhisupport.cpp:950-1117`, `qquickgraphicsconfiguration.cpp:236-322`): the AUTOMATIC
  cache is on unless `Qt::AA_DisableShaderDiskCache`, `QT_DISABLE_SHADER_DISK_CACHE`, `QSG_RHI_DISABLE_DISK_CACHE` (the
  doc text names `QSG_RHI_DISABLE_SHADER_DISK_CACHE`; the code reads the first spelling, `:842-844`) or
  `setAutomaticPipelineCache(false)`. One file per application and per backend:
  `<QStandardPaths::CacheLocation>/qtpipelinecache-<buildAbi>/qqpc_<backend>` (`:950-984`). It is read at QRhi creation
  (`preparePipelineCache` -> `setPipelineCacheData`, called from `createRhi`, `:1296-1298`) and written ONCE, in
  `destroyRhi`, only if the QRhi is not device-lost (`:1306-1315`); windows with Dialog/Popup flags do not save
  (`:991-995`). The save flag `EnablePipelineCacheDataSave` is set on the QRhi only when saving is enabled for the
  window (`:1137-1161`). Explicit file names win: `setPipelineCacheLoadFile` / `SaveFile`, or the env vars
  `QSG_RHI_PIPELINE_CACHE_LOAD/SAVE` (not allowed by the project's no-env-flag rule; use the API). The writes use
  `QSaveFile` (atomic). With several windows the single automatic file holds the data of whichever QRhi finalizes last
  (doc `qquickgraphicsconfiguration.cpp:309-319`).
- Imported device: the config's pipeline-cache settings are still read (the N06/N07 facts doc A6: they sit outside the
  `!importedDevice` branch of device creation and Qt's own file logic is independent of device ownership).

What this means for N3.x:
- Pipelines the core creates on Qt Quick's QRhi (the frame driver's `window->rhi()`) go into that QRhi's one
  `VkPipelineCache`, and Qt Quick saves them automatically at window teardown, as long as saving is enabled. The core
  need not own a file for those; it must not disable Qt's automatic cache, and a window the saver kills hard writes
  nothing (the save happens only in an orderly `destroyRhi`; a device loss never saves). Decide whether a screensaver
  exit is orderly enough; if not, set an explicit `pipelineCacheSaveFile` per window and the core can write earlier
  itself through `rhi->pipelineCacheData()`.
- The core's own raw Vulkan pipelines (D5.3 services) are NOT in that cache. Raw pipelines need their own
  `VkPipelineCache` and file, with the same checks as Qt's header (driver version, vendor, device, UUID, our own
  version). The job-thread QRhi (N2b) is a second QRhi with its own `VkPipelineCache`; it saves nothing unless the core
  calls `pipelineCacheData()` on it and writes a file of its own.
- The automatic file is one per backend and not per window: the multi-display saver (one QRhi per window) saves only the
  last window to close. Give each window an explicit file (`setPipelineCacheSaveFile`/`LoadFile` through
  `QQuickGraphicsConfiguration`), per display or one shared and merged by us. UNSETTLED: whether a file loaded by two
  QRhis of different windows is safe; each calls `setPipelineCacheData` independently with `QSaveFile` atomic writes, so
  reading is safe, but the last writer wins.
- A Qt, driver or GPU change silently drops the cache (a rebuild with a cold compile): warm-up (N3.6) must not rely on
  the cache having data.
- `releaseCachedResources()` can clear collected pipeline data on some backends; do not call it before the save.

**Section 11. Device loss: reporting, what Qt Quick does, what the core rebuilds.**
- Reporting. `QRhi::isDeviceLost()` and `FrameOpDeviceLost` (`qrhi.cpp:11296-11302`, `:11860-11866`: "may also be
  recoverable by releasing all resources, including the QRhi itself, and then recreating all resources").
  Vulkan: `VK_ERROR_DEVICE_LOST` from `vkAcquireNextImageKHR` (`VK qrhivulkan.cpp:2728-2733`), submit, present and
  fence waits (`:2888-3058`) sets `deviceLost` and returns `FrameOpDeviceLost`; it logs `VK_EXT_device_fault` detail
  when the device has it (`printDeviceLossErrorInfo`, `:4184-4267`, flag `caps.deviceFault`). After loss, QRhi skips
  `vkQueueWaitIdle` and fence waits (`:1189`, `:2605-2612`). OpenGL: `contextLost` is set only when
  `QOpenGLContext::makeCurrent` fails and the context is no longer valid (`GL qrhigles2.cpp:706-742`,
  `:1833-1836`); `beginFrame`/`endFrame` then return `FrameOpDeviceLost` (`:2467-2468`). QRhi never queries
  `glGetGraphicsResetStatus` or robustness (search finds none), so a GL driver reset that leaves the context current is
  not detected by QRhi.
- Qt Quick, threaded loop (`TRL qsgthreadedrenderloop.cpp:591-599`, `:659`, `:694-702`, `:774-781`): on loss in
  `beginFrame`, `endFrame` or swapchain creation it logs "Graphics device lost, cleaning up scenegraph and releasing
  RHI", runs `teardownGraphics` (`:579-589`: `cleanupNodesOnShutdown`, `sgrc->invalidate()`, release the swapchain,
  `destroyRhi` if Qt owns it), sets `rhiDeviceLost`, and posts a `FullUpdateRequest`. The next frame calls `ensureRhi`
  (`:879-899`), which creates a new QRhi (no `rhiDoomed` while `rhiDeviceLost` is set) and re-initialises the scene
  graph. `sgrc->invalidate` (`qsgdefaultrendercontext.cpp:147-221`) deletes textures, depth-stencil buffers, atlases and
  glyph caches and emits `invalidated`, which is connected to `QQuickWindow::sceneGraphInvalidated`
  (`qquickwindow.cpp:841-842`), emitted on the render thread ("all user resources tied to that context should be
  released", `qquickwindow.cpp:2571-2586`; with OpenGL the context is NOT current on a real context loss). The
  window-sized `sceneGraphInitialized` then fires again after the rebuild.
- `QRhi::create` on rebuild reuses `wd->customDeviceObjects` (`QSGR :1124`, `:1202-1210`): the same adopted
  `VkDevice`/queue handles. `QQuickWindow::setGraphicsDevice` only stores the value (`qquickwindow.cpp:4480-4484`).
  [DERIVED] after a true `VK_ERROR_DEVICE_LOST` on our device the rebuild would re-adopt a dead device unless the core
  replaces it. UNSETTLED: whether `setGraphicsDevice` called from the `sceneGraphInvalidated` slot (render thread)
  takes effect for the rebuild (it is a plain store, and the docs say it must precede scene graph initialisation, which
  has been undone), and the threading of that call. A hidden-host loss test (forced via a layer or TDR) settles it.

What this means for N3.x:
- Qt rebuilds: its QRhi, swapchain, scene graph, textures, atlases, glyph caches, its own pipelines and Quick items'
  resources, on the window (render) thread, with no core involvement, once the device itself is usable.
- The core rebuilds, on the `sceneGraphInvalidated` / `sceneGraphInitialized` edges: everything in its Window and Job
  scopes (D5 lifetime table): all QRhi resources it created (scene targets, meshes, buffers, pipelines, compute
  resources, SRBs), all raw Vulkan objects (they die with the device), the job-thread QRhi and its device-scope objects,
  and any texture wrapped from a native image. QRhi resources of a destroyed QRhi must not be touched (QRhi's
  deferred-release queue is cleared in `destroy`); use `QRhi::addCleanupCallback` (`qrhi.cpp:9673-9684`) to learn that a
  QRhi is going away.
- Detect loss yourself on the core's own frame edges: `QRhi::isDeviceLost()` after every `beginFrame` the core relies
  on, and a failing `QRhi::finish()`/submit on the job queue. On OpenGL expect false negatives (see above), so a
  GL "loss" arrives as a context-invalid makeCurrent only.
- Log `VK_EXT_device_fault` once (N3.6 already plans it); it needs the extension enabled on our device and Qt must
  see `caps.deviceFault` (assumed true for an imported device, N06/N07 facts A5).
- The rebuild must come from the last packet (N3.6): keep CPU-side copies of everything needed; GPU-held history
  (N3.9) is lost on a loss unless mirrored.

**Section 12. Release timing: `deleteLater` against `destroy`, and when the GPU object really dies.**
- `destroy()` releases or "requests deferred releasing of" the native objects; the C++ object stays valid and can
  `create()` again (`qrhi.cpp:3718-3736`). Every backend's `destroy()` moves the native handles into a release queue
  rather than deleting them (e.g. `QVkBuffer::destroy`, `VK :7225-7250`).
- `deleteLater()` adds the C++ object to a list that `QRhi::endFrame` (and the offscreen equivalent) deletes when the
  frame ends (`qrhi.cpp:3776-3782`, `:11877-11882`); outside a frame it is `delete` now. It only keeps the C++ instance
  alive until the end of the current frame; the native object's safety is the backend's deferred release, the same for
  both ("the underlying native graphics objects are never destroyed until ... not used by the GPU in an still in-flight
  frame", `qrhi.cpp:3749-3755`).
- Vulkan: `QVK_FRAMES_IN_FLIGHT = 2` (`qrhivulkan_p.h:30`, `resourceLimit(FramesInFlight)` `VK :5644-5645`). An entry
  records `lastActiveFrameSlot` (the slot of the last frame that recorded a use) and is destroyed in
  `executeDeferredReleases` when `currentFrameSlot == lastActiveFrameSlot`, or when it was never used
  (`lastActiveFrameSlot < 0`), or when forced (`VK :4829-4885`). `executeDeferredReleases` runs from `prepareNewFrame`
  at `beginFrame` and `beginOffscreenFrame` (`:2762`, `:3083`, `:2923`), after that slot's fence has been waited. So an
  object last used in frame N dies at the start of frame N+2 (the next time slot N%2 comes round) and not before the GPU
  is done with frame N; an unused one dies at the next `beginFrame`. Forced: `QRhi::finish()` does `vkQueueWaitIdle`
  then `executeDeferredReleases(true)` (`:3176-3222`); `QRhi::destroy` does the same (`:1184-1193`).
- OpenGL: no slots (`FramesInFlight` = 1, `GL :1759-1761`). `destroy()` appends to `releaseQueue`;
  `executeDeferredReleases` deletes EVERYTHING in it, unconditionally, at the next `beginFrame`, `beginOffscreenFrame`
  or at `QRhi::destroy` (`GL :1321-1349`, `:2474`, `:2534`, `:1296`). The GL driver orders its own commands, so a delete
  one frame later is safe.
- Dynamic buffers hold per-slot buffers: a destroyed Dynamic buffer releases both (`VK :7229-7240`).

What this means for N3.x:
- A resource the core stops using this frame can be `destroy()`ed or `deleteLater()`ed at once, with the same GPU
  safety; use `deleteLater()` whenever the C++ object may still be touched by recorded commands of the CURRENT frame
  (it must not be deleted before `endFrame`). The native object dies 2 frames after its last use on Vulkan, next frame
  on GL (never earlier than GPU completion).
- Memory is not returned at the moment of retirement: a retired scene target (N3.1, N3.7) keeps its VRAM for up to two
  further Qt frames on Vulkan. Budget peaks as live + retired-within-2-frames. If no frame comes (nothing is
  animating, the saver is idle) the release waits: call `QRhi::finish()` from the owner of the QRhi (the render thread)
  to force it, which also costs a full queue idle, so use it only at lifecycle edges, never per frame.
- On Qt Quick's QRhi we do not choose when `beginFrame` runs; a window that stops presenting leaves the queue
  undrained. For the core's job-thread QRhi it owns `beginOffscreenFrame`/`finish()` itself.
- Raw Vulkan objects the core creates (D5.3 services) get no deferred release: the core must apply the same "last used
  slot" rule itself, or wait idle.

---

## Round 3: N4 primitives

Same sources and marks as above (Qt 6.12.0 tag; `qrhi.cpp`, `qrhi.h`, `qrhivulkan.cpp` `VK`, `qrhigles2.cpp` `GL`; plus
`src/gui/opengl/qopenglfunctions.cpp` `QGLF` for the desktop GL extension flags). Sections 13 to 18 continue the
numbering; each answers one question of the N4 list in `Current_Plan.md` item 8b. Written 15 Nov 2026, research only.
Where a claim rests on my recollection of the Vulkan or OpenGL specification and not on a Qt line, it is tagged
`[DERIVED]` and its settling probe is named.

Findings that change a plan box before any section is read:
- `QRhiTexture::Format` has no two-channel float format (`qrhi.h:932-964`; the Vulkan map `VK qrhivulkan.cpp:1358-1417`
  has `R16F`, `R32F`, `RGBA16F`, `RGBA32F` and the unorm `RG8`, `RG16`, but no `R16G16_SFLOAT`). N4.i's "RG16F velocity
  attachment" cannot be created through QRhi. Section 14 gives the three ways out.
- The core's Vulkan device enables every supported feature (`native/core/src/vulkan_context.cpp:711-749`, same policy as
  Qt's own device, `VK qrhivulkan.cpp:895-913`), so the features QRhi reports from the physical device
  (`VK :984-995`, `wideLines`, `depthClamp`, `multiDrawIndirect`) are also enabled on the adopted device. Qt reports
  these from `vkGetPhysicalDeviceFeatures`, never from what an imported device enabled: if the core ever narrows its
  feature list, QRhi will still report them as true.
- `QRhiSampler` has no clamp-to-border address mode (`qrhi.cpp:5015-5021`: Repeat, ClampToEdge, Mirror only).

## N4.h shadow maps

**Section 13. Depth comparison sampling, depth-only passes, bias.**
- Compare ops. `QRhiSampler::setTextureCompareOp` (`qrhi.cpp:5024-5035`, `5128`; `qrhi.h:1104-1105`) takes Never
  (default, meaning compare off), Less, Equal, LessOrEqual, Greater, NotEqual, GreaterOrEqual, Always. Vulkan:
  `compareEnable = (op != Never)`, `compareOp = toVkTextureCompareOp(op)` (`VK :7879-7880`); the sampler is the combined
  image sampler of the binding. OpenGL: the compare state is a TEXTURE parameter, not a sampler object. When the bound
  sampler's op is not `GL_NEVER` QRhi sets `GL_TEXTURE_COMPARE_MODE = GL_COMPARE_REF_TO_TEXTURE` and
  `GL_TEXTURE_COMPARE_FUNC`, otherwise `GL_NONE` (`GL :4538-4554`, mapping `:3223-3241`), only when the texture's cached
  sampler state differs from the sampler's (`:4508`). The capability `caps.textureCompareMode` is true on desktop GL and
  ES 3.0+ (`:1057-1060`).
- Filtering. A `Linear` mag/min filter with a compare op gives the hardware 2x2 comparison filter on both backends
  (Vulkan: linear filter on a compare sampler; GL: linear filter with compare mode) [DERIVED]. Vulkan requires the
  format to support linear filtering for that; QRhi checks only `VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT`
  (`VK :5517-5520`), never the filter bit.
- Depth formats. `QRhiTexture::D16`, `D24`, `D24S8`, `D32F`, `D32FS8` (`qrhi.cpp:4630-4638`); Vulkan `D16_UNORM`,
  `X8_D24_UNORM_PACK32`, `D24_UNORM_S8_UINT`, `D32_SFLOAT`, `D32_SFLOAT_S8_UINT` (`VK :1408-1417`). A depth texture is
  sampled with a view whose aspect mask has the stencil bit removed (`VK :7643-7646`), so D24S8 and D32FS8 sample as
  depth. A depth texture created with the `RenderTarget` flag gets `DEPTH_STENCIL_ATTACHMENT` usage plus `SAMPLED`
  (`VK :7713-7718`); that is all a shadow map needs, and Qt's own example does exactly this with `D32F`
  (`qrhi.cpp:2643-2651`). GL: D16 and D32F and D32FS8 need `caps.depthTexture` (GL 3.0, `GL :996`, `:1578-1581`), D24
  needs `caps.depth24` (always true on desktop, `:1023`, `:1583-1584`), D24S8 also `caps.packedDepthStencil`
  (`:1586-1587`). QRhi checks neither the depth-attachment feature nor the filter feature on Vulkan.
- Depth-only passes. A `QRhiTextureRenderTargetDescription` with a depth texture and zero colour attachments is legal:
  both backends assert only `colorAttachmentCount() > 0 || depthTexture()` (`VK :8282`, `GL :6579`), the render target
  takes its pixel size and sample count from the depth texture (`VK :8367-8370`, `GL :6811-6814`), and Vulkan builds a
  render pass with no colour reference. GL binds `glDrawBuffers(GL_NONE)` for a target with no colour attachment
  (`GL :3759-3780`, the append at `:3768`). Vulkan gives the pipeline one default blend-attachment state when the
  pipeline has no `TargetBlend` (`VK :8935-8941`); with a subpass that has no colour attachments the attachment count is
  not checked [DERIVED], so the depth-only pipeline sets no `TargetBlend`.
- Bias. `setDepthBias(int)` and `setSlopeScaledDepthBias(float)` (`qrhi.cpp:7419-7437`, default 0) are baked into the
  pipeline: Vulkan sets `depthBiasEnable`, `depthBiasConstantFactor = float(bias)`, `depthBiasSlopeFactor` and leaves
  `depthBiasClamp` at 0 (`VK :8890-8894`); depth bias is not in the dynamic-state list (`VK :8828-8836`: viewport,
  scissor, blend constants, stencil reference, shading rate). OpenGL: `glPolygonOffset(slope, bias)` with
  `GL_POLYGON_OFFSET_FILL` (`GL :4402-4417`). No limit or clamp is imposed by QRhi on either. A different bias is a
  different pipeline. Both backends use `offset = slope * m + bias * r`, but `r` (the smallest resolvable depth step) is
  implementation-defined, and for a float depth buffer is not the same quantity on the two APIs [DERIVED], so the same
  integer is not the same bias in the two backends.
- Depth range. `QRhi::isClipDepthZeroToOne()` is true on Vulkan and false on OpenGL (`VK :5477-5480`, `GL :1394-1397`);
  `clipSpaceCorrMatrix()` remaps Z to 0..1 and flips Y on Vulkan, identity on GL (`VK :5482-5494`, `GL :1399-1402`).
  Qt's doc names shadow mapping as a case that must branch (`qrhi.cpp:11107-11113`).
- Cull. `QRhiGraphicsPipeline` cull mode Front is available; front-face culling is an alternative to bias for closed
  casters, not a replacement.

What this means for N4.h:
- Build the shadow map as `D32F`, `RenderTarget`, no colour attachment, one `QRhiTextureRenderTarget` with its own
  render-pass descriptor, sampled through a `Linear` sampler with `LessOrEqual` (or `GreaterOrEqual` for reversed Z).
  Compare direction (reference compared against the texel, "lit when reference <= stored" for `LessOrEqual`) is the
  same on both backends [DERIVED]; settle it with a one-texel test on both backends before any shader depends on it.
- The light matrix must be the corrected one (`clipSpaceCorrMatrix() * lightProjection * lightView`) for BOTH the depth
  pass and the lookup; the lookup reference then is `ndc.z` on Vulkan and `ndc.z * 0.5 + 0.5` on GL, branched on
  `isClipDepthZeroToOne()` (pass it in a uniform, never a shader define: one shader, two backends). With the same
  corrected matrix on both sides, the Y flip needs no further handling in `uv = ndc.xy * 0.5 + 0.5` [DERIVED].
- No border colour exists: outside the light frustum the lookup clamps to the edge texel. Fit the frustum so every
  receiver is inside, or test the lookup against 0..1 in the shader and treat outside as lit.
- Bias is per pipeline and is not portable as one number: author the constant in device-independent terms (a world
  or texel-size value turned into the integer per backend) and store the slope factor separately, then measure the
  acne/peter-panning balance on both backends. Do not promise bit parity of the two shadow images.
- GL stores compare state on the texture: one depth texture sampled by both a compare sampler and a plain sampler in
  one frame re-sets the texture parameters at each bind (`GL :4538-4554`). Keep a shadow map on one sampler.
- Give the depth pass a trivial fragment stage. UNSETTLED whether a vertex-only QRhi pipeline links on GL (Qt's
  validation does not decide it; it links one program from the stages given); the cost of an empty fragment shader is
  nil, so do not find out.
- UNSETTLED, and settled by one probe at device creation, recorded next to the existing facts
  (`native/core/src/vulkan_context.cpp:783-805`): `D32_SFLOAT` for `DEPTH_STENCIL_ATTACHMENT` and
  `SAMPLED_IMAGE_FILTER_LINEAR`, because Qt checks neither. Fail closed to `D16` (mandatory for sampling and depth
  attachment in Vulkan [DERIVED]) if the probe says no.
- UNSETTLED: whether a depth-only GL framebuffer is complete without `glReadBuffer(GL_NONE)` on the 4090's driver (QRhi
  never calls `glReadBuffer` for a colourless target; it does so only in the resolve blit, `GL :4071`, `:4149`).
  Qt's documented example creates one (`qrhi.cpp:2646-2650`), so it works in practice; the first shadow harness frame
  settles it.

## N4.i motion blur and trails

**Section 14. Velocity attachment, mixed MRT, tile-max over storage images.**
- Formats. There is no `RG16F`. Candidates: `R16F` x2 (two attachments), `RG16` (UNORM), `RGBA16F` (8 bytes). `R16F`,
  `RGBA16F` need `floatFormats` (GL 3.0, `GL :994`, `:1614-1620`); `RG16`, `R16` need `caps.r16Format`
  (`:993`, `:1608-1612`), true on desktop GL always (`QGLF qopenglfunctions.cpp:454-457`). Vulkan maps them to
  `R16_SFLOAT`, `R16G16_UNORM`, `R16G16B16A16_SFLOAT` (`VK :1377-1382`, `:1372-1373`).
- Mixed MRT. One `QRhiColorAttachment` per target, each its own texture, resolve texture and format;
  `MaxColorAttachments` is `maxDrawBuffers` / `maxColorAttachments` (earlier section 8). Both attachments of an MSAA
  target need the same sample count; a multisample 2D texture is `MultisampleTexture` (true on both). Each attachment
  resolves to its own resolve texture: Vulkan in the render pass, GL with one `glBlitFramebuffer` per attachment
  (earlier section Q2), a box average (Vulkan) or a nearest blit (GL, `GL :4075-4078`, `:4153-4156`): an average of
  velocities across an edge is a wrong velocity on Vulkan and an arbitrary sample on GL. The two backends do not give
  the same resolved velocity at silhouettes [DERIVED].
- Clear. One `colorClearValue` writes every colour attachment (earlier section 8). A velocity of zero must therefore be
  the colour the main attachment clears to (usually zero), which excludes `RG16` UNORM with a 0.5 bias (a clear of 0
  would mean maximal negative velocity) unless the encoding is chosen so zero is no motion.
- Blend. `setTargetBlends` takes one entry per attachment (section 8; `PerRenderTargetBlending` on GL 4.0+): colour with
  blending, velocity with `enable = false` and `colorWrite = R|G` (last writer wins, translucent surfaces overwrite).
  Qt does not check blendability of a format; the core's device probe settles it (section 8 UNSETTLED).
- Storage images and the tile-max. `QRhiTexture::UsedWithLoadStore` (`qrhi.h`, Vulkan `VK :7724-7725` adds
  `STORAGE_BIT`; GL `GL :6363-6377` uses immutable `glTexStorage*`, refuses compressed formats `:6258-6261`, and the
  feature needs `caps.imageLoadStore` = desktop GL 4.2+, `:988-991`, `:1574-1575`). The image binding on GL is
  `glBindImageTexture(binding, tex, level, layered, 0, access, glsizedintformat)` (`GL :4886-4904`): the shader's
  `layout(...)` format must match the texture's sized format. Vulkan's `isTextureFormatSupported` checks only the
  sampled bit (`VK :5517-5520`), but an unsupported usage fails `vmaCreateImage` and `create()` returns false with a
  warning (`VK :7735-7746`), which is fail-closed. GL silently accepts and reports a GL error later.
- Valid storage formats. Not stated in Qt. Vulkan guarantees storage-image support for the 8-bit RGBA, 16-bit and 32-bit
  float RGBA and 32-bit single-channel formats; two-channel and `R16F`/`R16`/`RG16`/`R8` need the device feature
  `shaderStorageImageExtendedFormats` [DERIVED, from the Vulkan format tables, not fetched]. The core already reads that
  feature and `STORAGE_IMAGE` for rgba8, rgba16f, rgba32f, r16f, r32f (`vulkan_context.cpp:783-805`). GL 4.2 images take
  rgba32f, rgba16f, rg32f, rg16f, r32f, r16f, rgba16, rg16, r16, rgba8, rg8, r8 and the integer forms [DERIVED]; Qt
  maps only the ones in `QRhiTexture::Format`.
- The reduction. A compute pass can read the velocity texture as an ordinary SAMPLED binding (`texelFetch`, feature
  `TexelFetch`, `GL :1071`, `:1680`; Vulkan always) and write one storage image at tile resolution; the velocity
  texture then does not need `UsedWithLoadStore`. Each compute entry takes its own pass (N3.3, D16).

What this means for N4.i:
- Do not plan on `RG16F`. Decide between (a) two `R16F` attachments (4 bytes per sample, zero is zero, the same memory
  as `RG16F`, one more attachment and resolve), (b) `RGBA16F` (8 bytes, simplest, doubles the bandwidth), (c) `RG16`
  with an encoding whose zero is no motion (for example sign-magnitude or squared-and-signed, or clear the velocity with
  a fullscreen draw). Prefer (a); measure it against (b) on the harness. This is an engineering choice and is made by
  measurement.
- The tile-max output is `R16F` or `RGBA16F` (storage-valid on both backends and already in the core's facts); extend
  the facts probe with the final choice before it is built, and write `layout(r16f)` or `layout(rgba16f)` to match
  `glsizedintformat`.
- Resolving velocity: the MSAA resolve is not a velocity-correct filter. Either render the velocity attachment without
  MSAA (a second, single-sample target: a different pass) or accept silhouette error and cap it in the blur shader with
  the neighbour-max. UNSETTLED which; it is a visual choice settled on the harness.
- UNSETTLED: sample counts for `R16F`/`RGBA16F` multisample targets per format on Vulkan (earlier Q1 UNSETTLED applies).

## N4.d planar reflections and probes

**Section 15. Cube render targets, `samplerCube`, mips.**
- Cube textures. `QRhiTexture::CubeMap` (`qrhi.h`), six layers. Vulkan: `CUBE_COMPATIBLE`, `arrayLayers = 6`, a cube
  sampling view with `layerCount 6` (`VK :7684-7685`, `:7708`, `:7633`, `:7652`); multisample cubes are refused
  (`VK :7564-7568`). GL: `GL_TEXTURE_CUBE_MAP`, six `glTexImage2D` faces (`GL :6243`, `:6341-6350`), and seamless cube
  filtering on desktop 3.2+ (`GL :1162-1163`); Vulkan cube sampling is seamless by default [DERIVED].
- Render to a face. `QRhiColorAttachment::setLayer(face)` ("cubemap face or array layer", `qrhi.cpp:2459-2466`).
  Vulkan makes a 2D view per attachment with `baseArrayLayer = layer`, `baseMipLevel = level`, one level and one layer
  (`VK :8303-8318`). GL: `glFramebufferTexture2D(GL_TEXTURE_CUBE_MAP_POSITIVE_X + layer, ..., level)` (`GL :6654-6656`).
  One `QRhiTextureRenderTarget` per face, all sharing one render-pass descriptor (`newCompatibleRenderPassDescriptor`
  of the first); six passes. A shared depth RENDERBUFFER is cleared per pass and needs no layout handling (earlier
  Q3: Vulkan adds an explicit barrier for renderbuffers).
- Not multiview. Multiview is only for 2D texture arrays (`qrhi.cpp:1026-1044`); the GL multiview branch is selected
  only for `ThreeDimensional` or `TextureArray` (`GL :6611-6637`). A cube needs six passes; a six-layer 2D array
  rendered with multiview and sampled as an array with a manual direction-to-face function is a different design and
  needs `QRhi::MultiView` (GL: `GL_OVR_multiview2`, `GL :1167-1170`; Vulkan: `multiview` feature, `VK :997-1008`), which
  is not assumed here.
- Tracking. QRhi tracks one usage state per texture, not per face (earlier section 9, `VK :5367-5441`): six
  passes writing six faces of one cube are six whole-image barriers, then one sampled barrier. Sampling the cube while a
  face of the same cube is attached is a feedback loop QRhi rejects in one pass ("Texture used with different accesses
  within the same pass", `qrhi.cpp:12151-12164`).
- Mips. `generateMips` needs `MipMapped` and `UsedWithGenerateMips` (`qrhi.cpp:10094-10095`). Vulkan blits per face and
  per level with `VK_FILTER_LINEAR` (`VK :4669-4749`, face loop `:4682`); GL `glGenerateMipmap(GL_TEXTURE_CUBE_MAP)`
  (`GL :4161-4164`). Both are plain box-like downsamples with no cube-edge awareness, not a roughness prefilter. QRhi
  cannot guarantee a format is blit-filterable (`qrhi.cpp:10097-10100`); `RGBA16F` is.
- Orientation. Each backend writes its framebuffer with its own Y convention (`isYUpInFramebuffer` true on GL, false on
  Vulkan, `GL :1384-1387`; `isYUpInNDC` the same, `VK :5467-5475`); cube-face sampling by direction is the same on both
  APIs [DERIVED], so a face rendered with the same view matrix on both can come out vertically mirrored on one of them.
  UNSETTLED until a per-face readback compares both backends; the fix is a per-backend up vector or applying
  `clipSpaceCorrMatrix()` to the face projection.
- Planar reflection (the other half of N4.d). The reflected camera renders to a 2D texture; sampling it by screen
  position must use the same convention the render used: take the lookup `uv` from the main camera's clip position
  (`ndc.xy * 0.5 + 0.5` after `clipSpaceCorrMatrix`), never from `gl_FragCoord / resolution` (origin lower-left on GL,
  upper-left on Vulkan) [DERIVED]. A mirrored view reverses winding: set the cull face for the reflection pass
  explicitly.

What this means for N4.d:
- The probe is six passes into one cube, then `generateMips` if mips are wanted for rough lookups (a prefilter is not
  free: if roughness is needed, an own compute prefilter is the same cost class as the six passes and writes the cube
  as a storage image, which is valid on GL (`GL :4892-4903`, `layered`) and Vulkan).
- Plan the probe refresh as a budgeted job: one face per frame is 6x cheaper per frame than six; the six-pass cost is
  not a QRhi limit but six render-pass starts, six barriers (one per face) and six FBO binds.
- Add a face-orientation parity test to the N4.d box (render the six faces with a distinct colour each on both backends,
  read back, compare), before a shader trusts a direction lookup.
- Reflection textures are 2D targets sampled in a later pass: standard, no feature gate.

## N4.e heightfields

**Section 16. Vertex-stage texture sampling.**
- There is no QRhi feature flag for it: the `QRhi::Feature` enum (`qrhi.h:1928-1982`) has no vertex-texture entry, and a
  search of `qrhi.cpp`, `qrhivulkan.cpp` and `qrhigles2.cpp` finds no vertex-texture limit being read. It is expressed
  as the binding's stage flags: `QRhiShaderResourceBinding::sampledTexture(binding, VertexStage | FragmentStage, tex,
  sampler)`.
- Vulkan: the stage flag becomes the descriptor's `stageFlags` (`VK :7164-7170`, `:8598`), and the pass tracker has a
  vertex-stage texture use with `VK_PIPELINE_STAGE_VERTEX_SHADER_BIT` (`VK :5312-5313`), so the barrier from a prior
  render or compute write is correct for a vertex read. Limits are `maxPerStageDescriptor*`, which QRhi never reads
  [DERIVED: large on desktop devices].
- OpenGL: sampler uniforms are program-wide, matched to a binding by combined binding number (`GL :4848-4872`); stage
  flags are ignored and the texture unit counter starts at 1 (`GL :4563`). The limit is
  `GL_MAX_VERTEX_TEXTURE_IMAGE_UNITS` (at least 16 on desktop GL 3.x [DERIVED]); QRhi does not query it. Vertex and
  fragment textures take distinct units.
- Shader. Use `textureLod(tex, uv, 0.0)` or `texelFetch` in the vertex shader; derivatives do not exist there. A bare
  `texture()` in a vertex shader is an implicit-LOD call that is not valid in the Vulkan vertex stage, and depending on
  the compiler may be rewritten or rejected [DERIVED]; do not rely on it. `texelFetch` is `QRhi::TexelFetch` (GL 3.0+,
  `GL :1071`, `:1680`; Vulkan always, `VK :5566`); `qsb` bakes it for SPIR-V and GLSL (the same family as N3.4's
  `textureLod`).
- Formats and filtering. `R16F`/`RGBA16F` filter linearly on both backends; `R32F`/`RGBA32F` linear filtering is
  optional in Vulkan [DERIVED] and QRhi checks only the sampled bit (`VK :5517-5520`). A 32-bit heightfield is read with
  `texelFetch` plus manual bilinear, or the facts probe confirms `SAMPLED_IMAGE_FILTER_LINEAR` for it.
- The texture a compute pass writes and the vertex stage reads: tracked (storage write to vertex-shader read), the same
  mechanism proved for `sampler3D` and vertex-input reads in N3.3's barrier proof (earlier Q7).

What this means for N4.e:
- A displaced grid needs no new primitive: an `R16F` or `R32F` heightfield, one binding with `VertexStage`, a shader
  with `textureLod`. Gate nothing on a feature flag; gate the format on the facts probe.
- Normals: compute them in the vertex shader from four `texelFetch` neighbours, or write a normal texture in the
  same compute pass; both are the same stage binding.
- The heightfield is a texture the host updates per frame (an upload batch or a compute write): count it in the
  per-frame budget like any stream.

## N4.k light shafts and N4.f fog

**Section 17. 3D textures: sampling and slice rendering.**
- Sampling. `QRhi::ThreeDimensionalTextures`: Vulkan always, GL `caps.texture3D` = GL 3.0 (`VK :5582-5583`,
  `GL :1094`, `:1696-1697`). A `ThreeDimensional` texture takes `QRhiTexture::setDepth`; the sampler's `addressW` is
  applied (`VK :7877`, `GL :4543-4544`: `GL_TEXTURE_WRAP_R`). A `sampler3D` in the fragment (or vertex) stage is an
  ordinary sampled binding; N3.3 already proved `sampler3D` reads of a compute write on both backends (earlier Q7).
  A 3D texture cannot be multisample, cube or array (`VK :7569-7585`, `GL :6209-6215`).
- Mips. `ThreeDimensionalTextureMipmaps` (since Qt 6.10, true on both, `qrhi.cpp:1022-1024`, `VK :5604-5605`,
  `GL :1718-1719`); Vulkan's blit halves Z as well (`VK :4685-4727`).
- Render to a slice. `QRhi::RenderTo3DTextureSlice` (`qrhi.cpp:928-931`): GL `caps.texture3D`, so true
  (`GL :1698-1699`, attach with `glFramebufferTextureLayer(..., level, layer)`, `:6611-6614`); Vulkan
  `caps.texture3DSliceAs2D`, which is `apiVersion >= 1.1` (`VK :988`, `:5584-5585`), because the image is created with
  `VK_IMAGE_CREATE_2D_ARRAY_COMPATIBLE_BIT` when it is a 3D render target and QRhi makes a 2D view of one slice
  (`VK :7687-7700`, view `:8303-8318` with `baseArrayLayer = slice`). Qt warns, and the validation layer complains, if
  the instance was created with API 1.0 (`VK :7693-7694`). `caps.apiVersion` is the instance's, lowered to the device's
  (`VK :649-662`): for the core's adopted instance it is what the `QVulkanInstance` reports. UNSETTLED: that number on
  this machine's adopted instance; the core's facts probe reads it once (one more line next to
  `vulkan_context.cpp:783`).
- One render target per slice, one pass per slice: a 64-slice froxel volume is 64 render-pass starts and 64 whole-image
  barriers (QRhi tracks per texture, earlier section 9), each with its own FBO bind on GL. A compute pass writing the
  volume as a 3D storage image is one pass: `UsedWithLoadStore` on a 3D texture is valid on GL (`glTexStorage3D`,
  `GL :6369-6371`; bound layered, `:4892-4903`) and Vulkan (`VK :7724-7725`, 3D view for the storage binding
  `:7808-7821`).
- Formats: as sections 14 and 16 (`R16F`/`RGBA16F` filter on both; storage `rgba16f` and `r16f` are in the core's
  facts).

What this means for N4.k and N4.f:
- Prefer compute-written 3D volumes (one pass) over slice rendering (one pass per slice) for both fog volume and
  light-shaft density. Slice rendering is only the path for a backend with no `QRhi::Compute`; both of this
  machine's backends report it.
- Sample the volume with `sampler3D` with `ClampToEdge` on all three axes (no border mode, section header).
  The shaft/fog march samples at a few dozen points per pixel: use `RGBA16F` or `R16F` with a linear sampler, not a
  32-bit float without the filter probe.
- Gate nothing on `RenderTo3DTextureSlice` unless a slice path is built; if it is, read the flag at run time and take
  the fail-closed fallback to compute.
- The N4.f2 reduced-resolution volume is a normal 2D reduced target plus this 3D texture; nothing here needs a feature
  beyond those already named.

## Topology, lines and points

**Section 18. Primitive restart, line width, point size.**
- Restart. `QRhi::PrimitiveRestart` (`qrhi.cpp:762-775`). Vulkan: always true, `primitiveRestartEnable` set only for
  TriangleStrip and LineStrip (`VK :5538-5539`, `:8853`), restart index `0xFFFF` / `0xFFFFFFFF` by index type. GL:
  fixed-index restart, true on desktop GL 4.3+ and ES 3.0+ (`GL :964-977`, `:1647-1648`), enabled once for the context
  and then ALWAYS on, for every topology (`:975`). Qt's doc guarantees identical behaviour only for LineStrip and
  TriangleStrip (`qrhi.cpp:772-775`). So, on GL, an index buffer for a list topology that contains `0xFFFF` is
  interpreted as a restart, while Vulkan treats it as a vertex.
- Line width. `QRhi::WideLines` (`qrhi.cpp:817-822`): Vulkan `physDevFeatures.wideLines` (`VK :986`, `:5552-5553`), the
  pipeline's width is forced to 1.0 when false (`VK :8895`); GL `!caps.coreProfile` (`GL :1661-1662`) and the width is
  applied through `glLineWidth` for the `Lines`/`LineStrip` topologies only (`GL :4419-4425`). QRhi never reads the
  device's `lineWidthRange` (Vulkan) or `GL_ALIASED_LINE_WIDTH_RANGE`, so a width outside the range is on us. The core
  device enables `wideLines` when supported (all features are enabled, first section). Whether the product's GL context
  is a core or compatibility profile decides `WideLines` on GL: UNSETTLED here, read it from the live `QRhi`.
- Points. `QRhi::VertexShaderPointSize` is unconditionally true (`GL :1663-1664`, `VK :5554-5555`); GL enables
  `GL_VERTEX_PROGRAM_POINT_SIZE` (and point sprite in non-core) for desktop (`GL :1153-1157`); Vulkan needs
  `gl_PointSize` written in the vertex shader, and sizes above 1 need the `largePoints` feature (enabled by the core's
  all-features policy). The maximum point size is device-dependent and unread by QRhi.

What this means for N4.b and the other N4 primitives:
- The primitives in N4 draw triangles, instanced quads and compute-expanded geometry, none of which needs restart, wide
  lines or large points. Ribbon (N4.b) is a triangle strip or an expanded quad list: if a strip is used, write
  degenerate triangles (repeat an index) instead of the restart value, which is identical on every backend, or use an
  indexed triangle list. A restart index is therefore not used; if a primitive ever needs it, gate it on the live
  `PrimitiveRestart` flag and use strip topologies only.
- Lines of width other than 1 are not used: draw lines as camera-facing quads (N4.b's width variant). If one is needed,
  read `WideLines` at run time and store the device's line-width range in the facts; a fallback is a quad.
- Points above size 1 as `gl_PointSize`: avoid; use instanced quads (N4.c's sprites already are).

---

## Open items in one place
- D14 was not found (see the top); re-check this file against it.
- Round 2: section 8 settled by N3.4 (the blend facts read per device, the gate, `dualSrcBlend` not needed). Section 9
  settled by N3.4 but for the GL feedback loop on a sampled level (not exercised: the core never samples a texture it
  renders into). Section 10, two-window cache
  sharing. Section 11, `setGraphicsDevice` after loss and its threading, GL loss detection. Section 12, nothing open.
- Round 3: section 13, compare direction (one-texel test on both backends), `D32_SFLOAT` attachment and linear-filter
  facts, vertex-only GL pipeline link, colourless GL framebuffer read buffer. Section 14, no `RG16F` in QRhi (choose
  two `R16F`, `RGBA16F` or biased `RG16` by measurement), velocity resolve at silhouettes, storage-format facts for the
  tile-max output. Section 15, cube face orientation parity (per-face readback on both backends). Section 16, 32-bit
  height formats and linear filtering (facts probe). Section 17, the adopted instance's `apiVersion` for
  `RenderTo3DTextureSlice`. Section 18, GL profile (`WideLines`) and the device's line-width range.
- Q1: per-format Vulkan sample counts for the HDR format (check once per device).
- Q2: a depth-only format with the GL blit mask `DEPTH|STENCIL` (test D32F once, or use D24S8).
- Q3: depth `LOAD` hazard after a prior pass: a validated hidden-host run settles it.
- Q4: answered by N3.2's proof (`mesh_buffer_check.py --rounds forms`, 15 Nov 2026): the RTX 4090's Vulkan device
  reports `maxDescriptorSetUniformBuffersDynamic` 15, `minUniformBufferOffsetAlignment` 64 and `maxUniformBufferRange`
  65,536; the core records them once from the device it creates (`vulkan_device_facts`). Sixteen draws of one pipeline
  at sixteen dynamic offsets equal sixteen passes bit for bit on both backends.
- Q5: answered by the same proof: `qsb` bakes `gl_DrawID`, `gl_BaseInstance` and `gl_BaseVertex` for SPIR-V and GLSL 460
  and 430, and HLSL 5.0 refuses them ("Unsupported builtin in HLSL: 4426"), so draw-parameter packs are SPIR-V and GLSL
  only (D15). QRhi reports `DrawIndirect`, `DrawIndirectMulti` and `ShaderDrawParameters` on both of this machine's
  backends, and the multi-draw with `gl_DrawID` is recorded on both and equals the per-batch form. Read back per backend
  (first vertex 4): `gl_DrawID` the batch and `gl_BaseInstance` 0 on both; `gl_BaseVertex` 4 on Vulkan and 0 on OpenGL
  (a non-indexed draw has no base vertex there). A direct draw's `firstInstance` 3 is ignored on OpenGL and moves the
  instance index on Vulkan (the reason for D15's "always 0"). `firstInstance` in indirect commands on GL 4.0/4.1 is not
  tested (no such device here; the core never sets it: its own commands carry 0, and since checkpoint audit 4, M1, a
  record's commands are uploaded with it written as 0).
- Q6: measured (`mesh_buffer_check.py --rounds stream_ring`, 15 Nov 2026): every QRhi route at 4 KiB to 288 KiB is
  within 0.05 ms of the pair's floor on both axes on both backends (the figures are in D5.3's stream ring row), so the
  pair is not built.
- Q7: answered by N3.3's proof (`compute_pass_check.py --rounds barriers`, 15 Nov 2026, the module of 686ae09c):
  consecutive records in which a draw reads what the next record's compute pass writes (vertex input, `drawIndirect`,
  storage and `sampler3D` reads) are clean under synchronisation validation with the layer's shader-access checks on
  (`syncval_shader_accesses_heuristic`, off by default: without it nothing is reported either way). The in-pass gap is
  real: a write-after-read pair recorded in one QRhi compute pass reports `SYNC-HAZARD-WRITE-AFTER-READ`, which is why
  D16 gives every compute entry its own pass.

## Lead rulings moved from `Current_Plan.md` (12 Dec 2026)

- Velocity attachment (formerly cited as section 14): QRhi has no RG16F, so "RG16F kept" cannot be built natively. The
  native velocity is two R16F attachments, the same bytes as RG16F; RGBA16F only if the measurement shows two
  attachments cost more. A biased RG16 is refused: the single MRT clear value cannot encode zero velocity in it. The
  velocity resolve differs by backend (Vulkan averages, OpenGL blits nearest), so velocity resolves through the core's
  own per-sample pass (D14 point 10), nearest, on both.
- Light-shaft volumes (formerly cited as section 17): volumes are written by compute (one pass, D16), never by per-slice
  rendering (one pass per slice, and Vulkan 1.1 instance API for slices).
- Heightfield sampling (formerly cited as section 16): vertex-stage sampling uses the binding's `VertexStage` flag with
  `textureLod`/`texelFetch` (QRhi has no feature flag for it); the heightfield is R16F or R32F read with `texelFetch`,
  so 32-bit float filtering is never required.
