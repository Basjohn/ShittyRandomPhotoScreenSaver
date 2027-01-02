// The contract between this module and its one Python importer, rendering/native/ (D5.7).
//
// SRPSS_NATIVE_CORE_ABI is the version of everything the Python face calls or reads: the module's functions, their
// arguments, the keys of runtime_info(). It is raised whenever any of those changes, together with EXPECTED_ABI in
// rendering/native/loader.py (tests/test_native_core_loader.py fails while the two differ), so a module built from
// another commit is refused at load with one reason instead of failing somewhere later.
//
// 2 (N2.2): the host adapter and the frame driver (host_attach returns a handle; host_*, vulkan_instance_*,
// process_counters).
// 3 (N2.4): the composite (composite_create/set/state/destroy, composite_live); the hidden host's device pixel ratio
// (host_attach's sixth argument, host_set_dpr) and Qt Quick's target read back (host_read).
// 4 (N2.6): the GPU timer (host_gpu_timer, host_gpu_samples, gpu_timer_live), the known-cost pass (host_load), the
// hidden host's QRhi timestamps (host_attach's seventh argument).
// 5 (N2.3): the packet reader (packet_reader_open/read/head/frame/drop/retire/release/state/close, packet_reader_live)
// and the compiled-in frame schemas (frame_schemas).
// 6 (N2.5): Spectrum on a composite (composite_spectrum_bind/unbind/present/drop/head/state/wait_paused/resume,
// composite_update, spectrum_block, spectrum_block_layout; composite_live's Spectrum counts), the packet reader's
// pause_in_copy hook (packet_reader_wait_paused/resume) and its post-copy retiring check; a reader handle owned by its
// references (packet_reader_close never deletes under a read; packet_reader_live's "closing"); the identity checked before
// the schema.
// 7 (N2.5 rule (a)): the Spectrum card's window maps (window_from_target, item_from_window replace item_from_target):
// the target's pixel is rebuilt as the window's and mapped by the Python renderer's own float32 rows.
// 8 (N2.5 round 4, the standing port rule): the Spectrum program (composite_spectrum_program: the fragment pack loaded
// at run time; composite_spectrum_settings: Settings-derived members by name, packed by program_blocks.h);
// spectrum_block takes the pack and the settings; spectrum_block_layout takes a pack; the composite's surface_format
// option (rgba8, rgba16f; N2.5 rule (a)). Round 4 never compiled (limited-API macros): round 5 is ABI 8's first build.
// 9 (N2.3 leftovers, audit 14 Nov lows): the packet reader's controls split (skip_seqlock is now skip_head_seqlock and
// skip_copy_reread) and copy_while_retiring added; packet_reader_state no longer has dropped_through. The N2.5 audit's
// fixes: the composite's pixel_ratio option (the window's own logical-to-framebuffer ratio per axis, H1); a Spectrum
// content that failed to build reports content_failed/content_failures once and is not rebuilt every frame (M2).
// Also 9 (N2.9, generic mode content, built in the same round): composite_mode_bind/unbind/program/settings/drop/head/
// state/retire, mode_blocks, mode_program_layout, program_block_pack; packet_reader_open's schema argument;
// composite_live's mode counts; the Spectrum program refused when it does not take the current settings (audit L4).
// 10 (N2.9 round 2, audit 14 Nov N29): the generic pass in the product 2D shaders' shape (one block of its own filled
// by name from the core's conventions, the settings and the record; v_uv); composite_mode_card, mode_core_members;
// mode_blocks takes the card and the target and returns one block per pass; composite_window_pixels (Qt's own
// framebuffer, L1); the composite's fade_ms option (M1) and its shown/shown_opacity/fading state; a Spectrum call on an
// item that draws a mode is refused (L3), composite_spectrum_present included; the states' refused_frames,
// last_refusal, content_failures (M2, M4).
// 11 (N4.a, the fullscreen pass and image sampling): a pass's samplers bound by name in its program's declaration
// (samplers: [{name, texture, filter, wrap, mips}]); its location-0 input named v_uv or vUv (mode_program_layout's "uv"
// is that name); composite_mode_texture and composite_mode_texture_remove; composite_live's mode_texture counts;
// composite_mode_state's textures, texture_uploads, textures_resident, textures_lost.
// 12 (N2.9 round 2's audit): v_uv is the item's oriented uv from the card (M6; vUv unchanged); composite_content_status
// (M4, M5: draws, failures, refused_run, failing); the surface clears a target its content never wrote (M4; the
// state's surface clears); composite_window_pixels only from the item's last sync, invalid when stale (L1, M3);
// an unbound stream keeps its last frame (L3); the content latch keyed on the target's generation, the program and the
// settings, not the card, with a bounded retry (L4); mode_core_values (L6); the states' content_failing, refused_run
// and the reader live JSON's state_json_off_gui_thread (L2).
// 13 (N2.8, R-NEW: the Vulkan card's diagonal break): the composite's vertex stage puts the item's quad on whole pixels
// of its render target wherever the item is placed (the block's viewport member); composite_state's origin_shift (the
// last draw's shift of the item's origin, per axis, in target pixels).
// 14 (N3.8, D9's job service): the Vulkan device's second queue and job service; composite_mode_texture's in_frame
// control; composite_mode_on_lost (the lost edge); job_counts, job_services_state, job_services_wait_idle and
// job_service_self_test; composite_mode_state's texture_jobs, image_changes and textures_lost_edges; the host state's
// device queues and job_service; the frame driver state's retired_outputs_released and window_edges.
// 15 (N5.7a, the background layer; the N3.8 audit): composite_mode_still (a generic mode drawn with no stream);
// composite_set's layer (content, background: recorded first) and opaque (Qt's opaque pass); composite_state's surface
// kept_records and layer, its sync's material_blending and layer; composite_mode_state's still, still_kept and
// textures_lost_listener (cleared by composite_mode_retire, L4); the frame driver state's window_retire_frame_requests
// and window_retiring (M2); window edges counted once per frame (M1; window_edges_self_test); the job service's device-loss, thread-start and
// briefJson rules (L1-L3), its self-test's lose_device, fail_thread_start and running_state; the commit's two phases (L5).
// 16 (N5.7b, the backdrop pyramid; backdrop.h): backdrop_create/set/build/levels/state/destroy and
// backdrop_pyramid_sizes; composite_live's backdrop_items, backdrop_pyramids, backdrop_resources and backdrop_builds;
// the GPU timer's pass kind 4 (backdrop); the frame driver state's backdrop_builds and window_backdrops. Backward
// compatible for every earlier caller: the surface's drawn generation and window placement and the frame driver's
// backdrop step after the background layer are additions; primeForLoad transitions every mip level (one for every
// single-level target, as before).
// 17 (N3.1, scene targets; D14, scene_targets.h): a program's "targets" and a pass's "target", "attachments", "depth"
// and capture steps ({"name", "capture"} with an empty pack); samplers naming "<target>.<attachment>"; the blend
// "additive" (ONE, ONE: emitted light, Bubble's ambient light); at most 16
// passes (8 before); composite_mode_target_size, composite_mode_target_read and composite_mode_target_pixels (harness);
// scene_sample_counts_control (the clamp's control); scene_depth_prime_control (build round 2: rule C for depth's
// control) and composite_live's scene_target_depth_primes (still 17: round 2 of the same unmerged N3.1); round 3 (D14
// point 10, still 17): an attachment's "resolve" ("average" or "nearest"), the core's nearest resolve in place of
// QRhi's depth resolve, scene_nearest_first_sample_control (its control), composite_live's
// scene_target_nearest_resolves and the readback's "<target>.depth" when multisampled; audit 2 (still 17):
// scene_resolve_prime_control and composite_live's scene_target_resolve_primes; R-223 (still 17): gpu_timer_ring_simulation
// (GPU-free), the timer state's abandoned_slots, the OpenGL hidden host's frames finished; scene_target_next_allocation, scene_target_viewport and
// scene_target_clamp (GPU-free); composite_live's scene_targets, scene_target_textures, scene_target_bytes,
// scene_target_allocations, scene_target_steps and scene_target_readbacks; composite_mode_state's scene_targets,
// target_reads_requested and target_readback_pending; a program's layout JSON carries targets and each pass's target,
// capture, attachments, depth and frag_depth. Backward compatible for every earlier program (no targets: N2.9's passes).
// 18 (N3.2, meshes and buffers; D15, mesh_buffers.h): a pass's "vertex" (its vertex pack after its fragment's; a batched
// pass's draw-parameters pack after that) and geometry ("topology", "vertices", "instances", "first_vertex", "mesh",
// "instance_from", "storage", "cull", "front_face", "indirect", "draw_count", "batches", "batch_count"); a blend as a
// full declaration; a program's "streams"; the record's f32 field kind (frame_abi_generated.h); composite_mode_mesh and
// composite_mode_mesh_remove; the core member uMatrix filled for a pass with its own vertex stage and u_srpss_batch;
// the conventions block's z (clipTopDown); every block in one arena given by dynamic offsets (N2.9 and N3.1's passes
// too, their outputs unchanged); mesh_buffer_control (harness), mesh_buffer_arena_layout (GPU-free) and
// vulkan_device_facts; composite_live's mesh_buffers_* counts; composite_mode_state's meshes and mesh_buffers.
// Backward compatible for every earlier program. Within 18 (before its first use, the lead, 15 Nov): an f32 stream's
// "used" (a u32 field under an at_most rule within its count; only the used bytes are written), mode_blocks' optional
// clip correction, and composite_live's mesh_buffers_records_timed, _record_ns and _stream_write_ns. Within 18 after
// checkpoint audit 4 (the lead, 15 Nov; no consumer yet): an instance stream is drawn exactly its used records (another
// instance count refuses the draw), the draws' counts are checked against their buffers at the record (a count past
// one refuses the draw), mesh_buffer_control's instances_past_used, composite_live's mesh_buffers_draws_refused and
// the mesh-buffer state's draws_refused.
// 19 (N3.3, compute passes; D16, compute_passes.h): a program's "buffers" and "images"; a compute entry in the pass list
// ({"name", "compute": true, "trigger", "groups", "bindings", "samplers"}, one compute pack); the core member
// u_srpss_compute (a uvec4); a draw's "storage", "instance_from" and "indirect" naming a storage buffer, and its samplers
// a storage image (sampler3D for a 3D one); a mesh declaration's "storage"; the lost edge's "state:<resource>" names;
// composite_mode_image_size, composite_mode_storage_read and composite_mode_storage_data (harness), compute_control
// (harness); composite_live's compute_* counts; composite_mode_state's storage, storage_reads_requested,
// storage_readback_pending and storage_held; vulkan_device_facts' queue_family_compute,
// shader_storage_image_extended_formats, max_compute_work_group_count_x, max_compute_work_group_invocations and
// storage_image_formats. Backward compatible for every earlier program (no compute: N3.2's passes).
// 20 (N3.4, transparency and post-processing as shared stages; D17, post_stages.h): a target's "transparency" ({"of",
// "borrow"}) and "mips"; a transparent pass's sorted pack ("sorted": true, the pack after its others); the steps
// {"transparency_resolve", "alpha"}, {"bloom"}, {"defocus", "onto"} and {"composite", "scene", "glow"} (an empty pack
// each); a sampler naming "<bloom step>.glow"; stage_control (harness); composite_live's stage_* counts; the targets'
// state's transparency_fallbacks and each target's transparency_of, borrow and mips; composite_mode_target_pixels'
// "level" (a mipped target's every level read back); vulkan_device_facts' independent_blend, sample_rate_shading and
// color_attachment_blend. N3.1's check of differing attachment states reads the core's device facts (independentBlend on
// Vulkan), never QRhi's PerRenderTargetBlending. Backward compatible for every earlier program (no stage: N3.3's).
// Within 20 (the proof's findings, before any consumer, the lead, 15 Nov): stage_control's skip_read_chain;
// composite_live's stage_records_timed and stage_record_ns; a defocus read level past defocusReadLevelCap is refused;
// stage_control's time_defocus_draws and composite_live's stage_defocus_timed, stage_gather_gpu_ns, stage_sprites_gpu_ns
// and stage_defocus_time_skipped (the defocus cost's diagnosis).
#pragma once

// 21 (N3.1c L3): scene_target_control (placement, one-pixel allocation bucket, bounded allocation steps) and
// host_invalidate_scene_graph (hidden-host harness; actual render-thread QQuickRenderControl invalidation).
// 22: scene-target scissor controls and stage_control's flush_defocus_draws (same boundaries without queries).
// 23: isolate the three flush_defocus_* sites; composite_live's stage_defocus_flushes proves which boundaries ran.
// 24: complete mip readbacks with level-relative content; bounded stage allocation/build fault controls and counters.
// 25: OpenGL declaration-only and compute-tracker-only defocus diagnostics, with counters of actual controlled flags.
// 26 (N5.1, the Oscilloscope): a program's "unread", the record's fields it reads nowhere (a stage it leaves out reads
// them: the Glow 0 program's bloom strength); each must be a field of the record that no pass, draw or stream reads, any
// other record field no pass reads is refused as before. The program's layout JSON carries "unread". Backward
// compatible for every earlier program (no "unread": ABI 25's check).
// 27 (N5.1, the lead's decision 21 Nov: Python's SceneTarget is the oracle): the core member u_scene_item (the item's
// cover in the target's pixels, from the card: mode_core_members, mode_core_values); the composite step's forms read it
// (their texel, glow and dither from the item's own pixel, discarded outside the item) and a bloom step's first
// downsample starts from the item's own pixel in a surface-sized source; stage_control's bloom_at_target_origin (its
// negative control). A new stream's first sync clears the old stream's frame whatever that read is (an admission-
// rejected first frame left the previous mode's frame shown). Unchanged for an item that covers its target.
// 28 (checkpoint audit 10; the lead's decisions, 21 Nov): H1, a surface-sized scene target of a program with a composite
// step takes Python's SceneTarget geometry (sceneAnchor: the item's pixel at its content's bottom left, the content the
// 64-pixel bucket of the item's cover), so it holds the light past the item's right and top edges that Python's
// allocation slack holds; the composite forms read the scene at the item's texel. M2, the card's optional "scene_item"
// (Python's item_pixel_rect in the target's pixels) is the core's one source of the item's rect (u_scene_item; no
// re-derivation). M3, a bloom or composite step under a turned card is refused (its anchoring is unturned only).
// 29 (N5.1, turned-card anchoring; checkpoint audit 10 M3): a composite step may declare "scene_frame": "window" (the
// mode's Python scene drawn through Quick's window, unturned: the Oscilloscope turns at the vertex). Under a turned card
// such a program's surface-sized scene target takes Python's SceneTarget geometry in the window's frame (sceneAnchor:
// the item's window rect, from scene_item through window_from_target, its bucket the content), and the composite forms
// read the scene, glow and dither key at Python's texel through the core members u_scene_from_target_x/_y (the surface's
// pixel to the scene's texel; the surface's own, as at ABI 28, for an unturned card). A turned card's bloom or composite
// without the declaration is still refused. stage_control's scene_frame_surface (the negative control: the turned scene
// anchored in the surface's frame). Unchanged for an unturned card.
// 30 (N3.6, lifetime: the device loss): host_force_device_lost (harness: the hidden host's next frame takes the lost
// path, swap_device False its control); the host states' device_losses and lost_device_alive, the hidden host's
// loss_forced_pending and vulkan_live_devices, the device facts' device_fault. A window host replaces a lost Vulkan
// device itself (no call). Backward compatible for every earlier caller. Within 30 (N3.6's pipeline cache, the same
// unbuilt round): pipeline_cache_self_test (GPU-free) and pipeline_cache_directory (the harness's directory of the
// core's file); the job service's stop record's pipeline_cache_load and pipeline_cache_save. Within 30 (N3.6's release
// timing): host_detach's at_frame_edge (harness, a hidden host), raw_vulkan_counts, the frame driver state's
// raw_vulkan_released and no_frame_finishes, the GPU timer state's deferred_releases; every QRhi resource is retired by
// deleteLater (rhi_owned.h), the GPU timer's pool retired inside a frame goes to the device's deferred queue.
// 31 (N3.6, checkpoint audit 11): host_inject_device_lost (harness, Vulkan: Qt's queue answers its next submit, or
// every one with sticky, with VK_ERROR_DEVICE_LOST, so Qt's own QRhi reports the loss; M1), vulkan_device_create_failures
// (harness: forced device creation failures, and the injection's counts; M2), rhi_owned_counts (L1). The hidden host
// retries a replacement device it could not make at each next frame (its frames fail with the reason until then) and its
// state's replacement_pending, device_lost_marked and core_wrappers_live; a loss record's replacement_attempts,
// replacement_failures, device_already_lost, replacement_pending, retried_at_frame, core_wrappers_live_before and
// core_wrappers_live_after_invalidation; the hidden host's close record's core_wrappers_live_after_invalidation; the job
// service's stop record's told_device_lost and device_lost and its self-test's device_was_lost step (L2). RhiOwned is a
// class (rhi_owned.h). Backward compatible for every earlier caller.
// 32 (the lead's decision, 21 Nov: Spline Curve's long-take residuals fixed at the source): a mode's own pass reading
// v_uv on the surface draws over the card's own quad (mode_content.cpp cardQuad: Python's item quad, its strip's two
// triangles, exact corner uv turned as Python's vertex stage turns it), not the full triangle; scene-target passes, the
// core's steps, vUv passes and a card-less content are unchanged. stage_control's card_triangle (harness: the full
// triangle again, its negative control). Every generic mode's native frames may change (regression guards on the branch's ABI 31 build: every generic
// mode's harness on both APIs, Bubble variant a on one take).
// 33 (N5.4, Waveform's five C++ boxes): a target's "allocation": "exact" (the content's exact
// size, no bucket) and a drawable mipped target (a mipped target no defocus step reads: a depth and an explicit size
// allowed; a sampler reading an RGBA16F attachment's levels with "mips", whose chain the core's box kernel makes after
// each run on it, shaders/mip_box.comp, never generateMips; the layout JSON's targets carry "self_mips" and
// "allocation", their attachments "mips_read"; composite_live's scene_target_mips); composite_mode_texture's
// seventh argument half_float (an RGBA16F item texture, its chain generated on the GPU; the textures' state "format");
// kMaxModePasses 28 (16 before) and kMaxStorageImages 9 (8 before); compute_control's no_float32_linear (harness: a
// device without linear filtering of 32-bit floats), the device facts' linear_filter_formats (Vulkan's
// SAMPLED_IMAGE_FILTER_LINEAR_BIT per storage format) and the compute facts' linear_filter_formats and
// float32_linear_control; a linear sampler over a storage image this device does not filter linearly fails the
// content with its reason. Backward compatible for every earlier program and caller.
// 34: retired unused (N5.2c moved to 36).
// 35 (N5.4, the Waveform port's two core gaps): (1) an item texture with mips has its chain made by the core's box kernel
// (the lead's decision of 21 Nov: every level chain a sampler reads), shaders/mip_box.comp (RGBA16F) and
// shaders/mip_box_rgba8.comp (RGBA8), the texts rendering/gl_programs/mip_chain.py gives the Python renderer, on both
// upload routes (in the frame; a job uploads level 0 and the render thread makes the chain after the import), never
// generateMips; one kernel owner for the textures and the self-mipped targets (mip_chain.h); a device without compute
// refuses such a texture with its reason; composite_live's mode_texture_chains. (2) A composite step's "scene_frame":
// "oriented" (Python's orient_visualizer_scene_frame: Waveform's scene drawn in the content's orientation): under a turned
// card the scene target is Python's SceneTarget of the oriented frame and the composite reads Python's sceneTexel; the
// card's optional scene_oriented (the item's rect in the oriented viewport) and scene_from_window (the window's pixel to
// that viewport's), both or neither; a turned card of such a program without them is refused. Item textures with mips
// may draw differently where a level is made from an odd size (no product mode samples them before Waveform);
// backward compatible for every other program and caller.
// 36 (N5.2c with N4.j): a program's environment step ({"name", "environment": an item texture, "size": [w, h]}: N4.j's
// photo environment, post_stages.h; its copy "<step>.environment", its chain made by the core's box kernel (mip_chain.h,
// never generateMips), read with mips), the composite form "opaque" (no glow), composite_live's stage_environments and
// stage_environment_copies, and the lost edge's "mesh:<name>" (a mesh a content made again has nothing to upload from:
// the owner sends it again). Backward compatible for every earlier program (no program declares either; an owner without
// a mesh listener ignores the name).
// 37 (N4.i motion blur and trails, with N5.2d): a compute entry's "trigger": "draw" (dispatched at every record that
// draws the program's passes: a still's only compute trigger, the motion blur's tile max over this record's velocity);
// the target format "r8" (the trails' ghost buffer); an attachment a pass masks ("write": false) may be left unwritten
// by its shader; a setting scoped to one pass ("<member>@<pass>": the trails' ghosts, one pass a ghost from one pack);
// a pass's "viewport": "allocation" (the core's triangle over a scene target's whole allocation: the trails' edges);
// the item texture format rgba32f (composite_mode_texture's eighth argument full_float, no mips: Crumble's motion
// table). Backward compatible for every earlier program and caller (none declares any of them).
// 39 (black flicker at a transition's start on Vulkan): a content waiting for its textures or meshes keeps the frame its
// target holds (as a refused build does, M4) instead of recording no pass over a cleared target; composite_mode_state's
// waiting_kept counts those records. Backward compatible for every caller (only a waiting content's frame changes).
// 40 (N5.4, the Waveform port's own-camera scene): a record's f64 field fills a vec2, vec3, vec4 or mat4 member (its
// numbers the member's components times its elements, columns first) and its u32 field an int vector under a range
// rule at most 2147483647 (program_blocks.cpp recordFieldFits); the conventions block's w is 1 where the target's clip
// depth runs 0 to 1 (QRhi::isClipDepthZeroToOne: Vulkan, D3D, Metal; it was a reserved 0), read by
// rendering/gl_programs/conventions.py SRPSS_TARGET_CLIP_GLSL; a graphics pass's samplers take their declared wrap on W
// too (QRhi's default Repeat blended a 3D image's first and last slices; 2D samplers unchanged). Backward compatible
// for every earlier program (no shader before Waveform reads w or samples a 3D image in a graphics pass). And a
// composite step's "scene_rows": "up" (overlay_glow only): the scene holds OpenGL's rows (its bottom row at the
// target's memory row 0, Python's SceneTarget memory), read there by the composite through the new core member
// u_scene_rows_up (0 for every other program: their composites read as before). Waveform draws its scene so: drawn
// flipped, its anti-aliased edges met the multisample pattern mirrored and differed from Python's (the bloom carried
// them; one sample a pixel drew alike).
// 41 (N5.2f with N4.c): the storage state's device facts draw_indirect and draw_indirect_multi (QRhi::DrawIndirect and
// DrawIndirectMulti, compute_passes.cpp computeDeviceFacts) and mesh_buffer_control's hide_draw_indirect, the harness
// control under which an indirect pass is refused with its reason, both facts read false and the draw-parameters forms
// fall back to one draw a batch (mesh_buffers.h drawIndirectAvailable: the one answer every reader takes). Backward
// compatible for every program and caller (the facts are new keys; the control is off unless set).
// 42 (N5.6, Extruded Bubble's core boxes; reserved by the lead, 22 Nov): (1) the scene probe (scene_targets.h,
// cube_prefilter.h): a target's "cube": true (an explicit square size, one rgba16f attachment, one sample, exact; a
// D32F depth shared by its faces), a pass's "face": 0..5 into it (one render target per face, cleared per face, drawn
// in OpenGL's cube-map rows: the cube triangle's flipped uv and the uMatrix's extra Y flip; no culling), a prefilter
// step ({"name", "prefilter": <cube>}, an empty pack: probe.py's 32-tap cone filter per level and face into a stage
// cube, copied into the cube's level), a samplerCube reading "<cube>.<attachment>" with mips; the readback's
// "<target>.<attachment>#<face>@<level>"; composite_live's scene_cube_face_runs, scene_cube_prefilters and
// scene_cube_level_copies. (2) Geometry once per key (D3, geometry_arena.h): a storage buffer's {"name", "geometry":
// {"family", "key"}} form (read only; its key the record's u32 array of 8 words), composite_mode_geometry_arena(handle,
// name) naming the activation's arena, "<name>@previous" bindable by a compute entry (the rebase record), and
// composite_live's geometry_resident, _uploads, _failed, _released, _waits, _arenas, _reads_found and _reads_torn.
// (3) The drift pair check's readback: a compute trigger "once" (the entry's first record with its storage) and an
// entry's "readback": <a buffer it writes> (one a program, at most 4096 bytes), read once after its dispatch, taken
// at a later record and reported once (the content's state "check": floats and hex; one log line); composite_live's
// check_readbacks, check_readback_bytes and check_reports. (4) The limits: kMaxModePasses 28 to 48 (the missing-mesh
// mask one bit a pass) and kMaxSceneTargets 4 to 6 (the probe cube among them); the face's MAX_PASSES and MAX_TARGETS.
// (5) A pass's "when": a record u32 scalar; at a record where it is 0 a draw pass draws nothing and a defocus step makes
// none of its passes (never on a compute entry, capture, cube face, prefilter, bloom or environment step);
// composite_live's mode_entries_skipped.
// Backward compatible for every earlier program (none declares a cube or a geometry buffer).
// 43 (N5.2g with N4.g; reserved by the lead, 22 Nov): field recipes (field_recipe.h): composite_mode_field(handle,
// recipe_json, packs, blocks, pixels=None, (w, h), in_frame, deadline_ms) makes an item's field outputs (Edge Bloom's
// edge fields, Capillary Bloom's arrival and extent) from a flat list of compute dispatches over the recipe's images,
// recorded by one recorder in two forms (D9 point 5): a field job on the device's job service (the input photo uploaded
// by the job from `pixels`; its outputs published together under consecutive ids) or in the frame at the commit over the
// input's front (OpenGL, no service, a failed job, in_frame, and the core's deadline: a job past deadline_ms gives way
// at the next record); the outputs commit with the item's other textures. The mode texture format r32f (a field's
// output, never with mips). composite_mode_on_ready(handle, callable): the owner's ready edge, once per record that
// committed textures, with their names (the transition's start). field_recipe_check (GPU-free admission) and
// field_counts; the content state's "fields" and textures_ready_edges / _delivered; the job self-test's submit_field.
// Backward compatible for every earlier program and caller (no texture is a field's output unless sent so; the ready
// edge only calls a listener that is set).
// 44 (N5.6, Extruded Bubble drift): the program can declare up to 16 storage buffers, including geometry buffers.
// The existing limit of 8 storage bindings per compute entry still applies. Earlier programs remain valid.
// 45 (N5.6): reflected column-major mat3 members, including arrays, take nine numbers per matrix in settings and
// f64 record fields. Columns use the qsb matrix stride. Within 45 (N5.2h residuals, backward compatible): a composite
// or backdrop item deleted with its parent item leaves its handle table (destroy then returns False, a second destroy
// too); composite_live's backdrop_handles. Within 45 (N5.2h Fix 7, backward compatible): gl_shader_warm(sets),
// gl_shader_warm_state(with_log) and gl_shader_warm_stop(), the OpenGL program warmer (gl_warm.h); a caller of an
// earlier 45 build finds none and warms nothing.
// 46 (N5.6, Extruded Bubble's record and route; reserved by the lead, 27 Nov): a compute entry binding a geometry
// buffer is dispatched only at a record whose key for it is resident (ModeContent::geometryKeysResident); a held entry
// keeps its trigger, so u_srpss_compute's last-dispatch value names the last step it applied and the next record
// dispatches the window's suffix after it; composite_live's compute_geometry_holds. Backward compatible for every
// earlier program (an entry binding no geometry buffer is never held).
// 47 (N5.6, Extruded Bubble's program; awaiting the lead's reservation): a pass between a transparency target's first
// pass and its resolve may sample the owner's capture (<owner>.capture_colour / capture_depth: its own texture, copied
// before the first pass, which no capture of the owner follows there); the owner's attachments stay refused. Backward
// compatible for every earlier program (it only admits more). And the defocus step's gather reads the core member
// u_scene_rows_up (its block, the clip's and the sprites' alike) and steps its taps' rows by it: Python's +sin(a)
// where the program's scene holds OpenGL's rows (Extruded Bubble's near layer), mirrored as before where it holds the
// core's top-first rows; the scene's card (sceneAnchor) carries the program's rows as the composite's does. Backward
// compatible for every earlier program (no defocus step before Extruded Bubble's reads a scene in OpenGL's rows).
// A record naming no key for a declared geometry buffer (Extruded Bubble's first frame, before its drift has
// families) no longer waits the frame: the buffer binds a 16-byte zero placeholder (compute_passes.cpp emptyGeometry,
// never a residency) and the entries that bind it hold as before, so the first frame draws and fades in. Backward
// compatible (a record naming its keys is unchanged). And a pass writing an attachment with blending off beside one
// with it on is refused with a named error ("mixed blend", mode_program.cpp mixedBlendRefusal; R-256: OpenGL draws the
// unblended one with stale factors), on its own outputs and on its sorted pack's; a replace there is an enabled ONE,
// ZERO blend. Not backward compatible for such a program (none ships: the harness's two moved to ONE, ZERO).
// And defocusReadLevelCap is the layer's chain (its last level less two), no longer the even-built levels: Python reads
// every level, so Extruded Bubble's zoomed-in worlds drew in Python and were refused natively. Backward compatible (it
// only admits more).
// 48 (N5.5, Neon Lake's float heightfield; awaiting the lead's reservation): composite_mode_texture takes a ninth
// optional flag, red_float: the pixels are R32F floats (4 bytes a texel, rows top first, no mips; rendering/native/
// mode.py texture(format="r32f")), uploaded by the job service or in the frame like RGBA32F. A linear sampler over an
// item texture whose front holds 32-bit floats (RGBA32F or R32F, a field's output included) is refused with the reason
// where the device does not filter the format linearly (storageImageLinearFilter, as a storage image's since ABI 33;
// the harness control no_float32_linear), never drawn with an undefined filter; a replacement in that format rebinds
// through the build, which refuses. The content state's texture_jobs.builds counts the content's successful builds
// (pipelines made), so a replacement that only rebinds is seen keeping them. Backward compatible for every earlier
// caller (eight arguments unchanged) and program on a device that filters 32-bit floats (every device of this
// machine's); a program filtering a float32 item texture on one that does not is now refused, where it was undefined.
// Also (N5.5, Neon Lake's light shafts): an overlay_glow composite step takes an optional "shafts":
// "<target>.<attachment>", a shaft level whose red is the rays' light, sampled linear at the glow's uv (it covers the
// allocation, like the glow), times the block member u_shaft_colour (vec3, a setting or record field by the one rule)
// and the scene's coverage, added into the glow before the discard, the tone map and the dither test (Python's
// _with_shafts); with "shafts" its "glow" is optional, and without one the shafts alone are composited (Python's
// shafts bound in the glow's place at strength 0). The program's description names it ("shafts": "with_glow" or
// "alone"). Backward compatible: a composite without "shafts" is unchanged.
// 49 (N5.3, Extruded Spectrum and Sphere): an overlay or overlay_glow composite step takes an optional "fade": "none":
// its block's u_fade is a constant 1 instead of the content fade (rendering/native/mode.py CompositeStep(fade="none")),
// for a program whose own passes already carry the content fade (Sphere's per-fragment fade over its translucent
// shells, which a composite fade would apply twice); on an opaque form (which reads no u_fade) it is refused, as is
// any other value. The program's description names it ("fade": "none"). Backward compatible: a composite without
// "fade" applies the content fade as before, and every existing program's frames are unchanged.
// Also in 49: a depth-clear entry {"name", "clear_depth": <target>} with an empty pack (mode.py DepthClearStep) clears a
// scene target's depth to 1 (every sample, the whole texture) with its colour kept, between runs of draws on it
// (Sphere's silhouette masks, Python's glClear(GL_DEPTH_BUFFER_BIT)): the target's next run begins on its
// depth-clearing render target (PreserveColorContents alone: Vulkan's depth load op CLEAR, OpenGL's glClear of the
// depth), so no pass, pipeline or fragment is added. It follows a pass that drew into the target and precedes a draw
// pass on it; never a cube or transparency target, never "when", and refused between a transparency target's first
// pass and its resolve when it clears the owner. The descriptions name it (the pass's "clear_depth": true, the target's
// "depth_clear"). Backward compatible: a program without one makes no depth-clearing target.
// 50 (Order step 2's one C++ round: D6 / N6.7 mesh-shader readiness, N3.6 audit 11 M1 and M2 on Qt's threaded loop):
// every Vulkan device probes VK_EXT_mesh_shader (its features and properties) and is created with it and its supported
// meshShader and taskShader bits when meshShader is supported; vulkan_device_facts and a host's device facts carry
// "mesh_shader" (supported and enabled apart, the output and workgroup limits, why_unavailable). No mesh-shader pipeline.
// stage_control takes device_without_mesh_shader (harness only: the next devices made as if the extension were not
// offered). host_inject_device_lost also takes a window host (harness only: Qt's render loop meets the injected loss on
// the window's device), and a window's loss record carries qrhi_lost and qrhi_device_before. Backward compatible: no
// call changes for an earlier caller; a device without the extension is created exactly as before.
// 51 (NF, one row-order convention again): every program's scene holds the core's one row order, top row first, at
// its bucket's bottom left (sceneAnchor). The composite step's "scene_rows" (ABI 40) and the core member
// u_scene_rows_up (ABI 40, the defocus blocks' since 47) are removed: the composite forms read the scene and its glow
// mirrored to the image's top-first rows, and the defocus gather steps Python's +sin(a) taps as -sin(a), for every
// program. Waveform and Extruded Bubble draw so (rendering/gl_programs/conventions.py srpssTargetClip, their own
// passes' shader packs). Not backward compatible for a program declaring "scene_rows" (refused as an unknown key);
// every other program's frames are unchanged.
// 53 (Order step 6, the 3D swap fade and N3.6 Lifetime): a mode's build no longer creates its pipelines at once. Each
// pipeline's create is a warm unit, run at the records after the build (one or more a record, within 2 ms), and the
// content draws nothing until the last one ran (it keeps its held frame, or clears its target); a harness readback
// runs every unit at once. A warming record with no next frame coming (a still; a stream whose record brought no new
// frame, or whose frame is not a playing one) asks for the next record (the item's coalesced update(), as a finished job
// does; its sync records), so a rebuild at rest drains; a playing stream never asks. composite_content_status carries
// thirteen more values after the first four: binds, the bind whose frame the last drawn record drew (the drawn edge: a
// native mode's reveal fade starts at it), the warm units done (lifetime) and pending, the current build's pipelines
// created, their total and longest create time (ns) and its creates under 2 ms (the cache-hit proxy), the build's
// ordinal, its units and the records it spent warming, and the lifetime creates and their total (ns). state_json
// carries "drawn_bind" and "warm". Backward compatible for every program; a caller of composite_content_status reads a
// longer tuple.
// 54 (Layer L proof cost): additive GPU-free mode_blocks_prepare and mode_blocks_prepared diagnostic APIs retain an
// immutable schema/reflected program in an owned capsule; changing inputs use the same canonical block packer.
// Existing one-shot mode_blocks and production rendering contracts are unchanged.
// 55 (diagnostic material preparation): composite_mode_diagnostic_warm_all selects a default-off per-ModeSource
// policy, reported by diagnostic_warm_all in mode state, that completes queued pipelines and allows the same normal
// record to draw without requesting target readbacks or extra frames. Ordinary product warming is unchanged.
// 56 (explicit frame trace): default-off per-source admitted packet identity, latched only at a successful draw;
// separate composite_trace_identity_enable/composite_trace_identity APIs leave product content health unchanged.
// 57 (diagnostic material preparation v2): the source-owned diagnostic_warm_all policy also selects canonical
// in-frame preparation at new texture/field generations, permitting the same material record to draw without jobs,
// waits, extra frames or readbacks. Default product resource scheduling and submitted jobs are unchanged.
// 58 (N3.9, a display move keeps a mode's GPU-held history): composite_mode_storage_capture asks for a capture of every
// storage buffer at the next record (its own slot, never the harness readback's), composite_mode_storage_capture_state
// reads it (none, pending, landed) and composite_mode_storage_carry(source | None, target) hands the source's landed
// capture to the target composite as a seed, inside the core. The target's next storage sync whose program declares a
// buffer of it puts each buffer of the same name and size over its own before any pass (the edge's zeroing of it
// dropped) and its compute entries over seeded buffers alone keep their history (not fresh); no lost edge for it. The
// mode state carries "storage_carry". Backward compatible: nothing changes for a content that is never carried to.
// 59 (Current_Plan.md step 6, "First pipeline creates off the render thread"; pipeline_prime.h): on a device with a job
// service, a build's warm units are primed on the job thread first (a twin of each pipeline on the job QRhi, so the
// render thread's create hits the driver's cache); the warm step creates a unit once its prime ended, or in-frame after
// 15 s of waiting on it. composite_content_status returns 24 items: the 17 before, then the build's primed units, their
// compile ns, the units waited on, those created in-frame after the wait, those skipped, and the source's prime edges
// and units not ended yet (queued or priming). The job service's state carries "primes"; its backend's "primes", "prime_render_passes" and
// "prime_binding_sets". OpenGL and a device without a job queue are unchanged.
// 60 (Current_Plan.md 8.W (a), the Waveform floor cache): a scene target may declare "persistent": <a record u32
// field>, its content's key (single-sampled, no mips, no previous_frame, not a cube; its passes draw passes without
// "when", at least one, consecutive; no transparency target of it; the key checked at the accept). The record keeps
// its run whole (no begin, no clear, nothing recorded) while the target holds its last drawn run (the same build,
// allocation generation and content size) and the key equals the value that run was drawn at, and draws it whole
// otherwise. Keyed by value, never by a change flag: the render thread draws the latest record, so a flag set on one record
// a newer record replaced before any draw would be lost and the target kept stale. Before 60 a target's first run of every
// record began and cleared it, so no target kept content across records. runtime_info gains
// "mode_persistent_runs_kept" and "mode_persistent_runs_redrawn"; the target layout "persistent" (the key or null).
// Backward compatible: nothing changes for a program that declares none.
// 61 (Current_Plan.md 8.W (a)): a pass takes at most 16 samplers (was 8; kMaxPassSamplers, every device's per-stage
// minimum), so the Waveform floor reads its four cache attachments beside its eight maps. Backward compatible.
// 62 (Current_Plan.md 8.3's side defect): a hidden host's Qt Quick target is cleared at every frame, as a window's
// swapchain image is, to a transparent window colour: host_read's frame holds that frame's drawing alone. Before 62 the
// target was preserved (Qt Quick's clear never ran), so a pixel an item left below alpha 1 summed its light frame after
// frame; a frame over an opaque item is unchanged. Every Vulkan device made logs "[VULKAN_DEVICE] <name> (<type>),
// Vulkan <x.y.z>, driver <name info> (<version>), vendor <id> device <id>" through Qt's log (Linux_Plan).
// 63 (Current_Plan.md 13.1, R-282): a window's retire list is released at its window's sceneGraphInvalidated, outside a
// frame after QRhi::finish, whether a frame driver is attached or not. Before 63 only an attached driver released it
// there, so job outputs retired by the nodes of a window whose driver detached first (the Studio's retirement) waited
// for frames that never came and held a destruction barrier to its timeout. job_counts gains
// "job_images_released_at_invalidation". Backward compatible.
// 64 (R-302): a compute entry triggered by a record field also dispatches when an item texture sampled by an entry of
// the same field has changed since its last dispatch. A texture switches once its upload job is done, records after the
// one that named it, so before 64 work done once per land (Neon Lake's shoreline, Growth's sites) was done over the land
// before it and kept. Nothing changes for entries that sample no item texture. Backward compatible.
// 65 (Docs/Tasks/Design/N4_h_Shadows.md, the limits): a program declares at most 128 passes (48 before), 32 storage
// buffers (16), 12 scene targets (6) and 16 storage images (9), sized for the planned primitives on top of Extruded
// Bubble's program; the missing-mesh mask is a bit set of the pass limit. The face's MAX_PASSES, MAX_STORAGE_BUFFERS,
// MAX_TARGETS and MAX_STORAGE_IMAGES follow. Backward compatible: every program the older limits admitted is admitted.
// 66 (the floor's shading rate, A against B): a pass may declare "shading_rate" ("2x1", "2x2", one
// of QRhi's coarse rates), a per-draw fragment shading rate. A build admits it where QRhi reports VariableRateShading and the rate at the pass's
// sample count (logged once per build); its pipelines declare UsesShadingRate and its draws set the rate, then 1x1.
// Backward compatible: a program without the key draws exactly as before.
// 67 (Docs/Guides/Upscalers_DLSS_FSR.md, 19 Dec): the defocus highlight sprites' exact cull on Vulkan (defocus_cull.comp,
// one indirect command a 256-texel segment of the read level; pixels unchanged) and stage_control's harness names
// skip_defocus_sprites, defocus_sprites_no_fill and defocus_sprites_uncull (the cost split and the cull's A/B);
// upscaler_facts(vk_device, module_dir), DLSS and FSR built in and available on a core device; vulkan_device_facts'
// physical_device_handle and enabled_device_extensions; the upscalers' instance and device extensions enabled where
// offered. Backward compatible: a program draws exactly as before.
// 68 (the same guide, stage 2): upscaler_benchmark(vk_device, width, height, frames), each built-in upscaler's GPU
// time at each quality mode on synthetic inputs; vulkan_device_facts' queue_family and queue_count. Backward
// compatible.
// 69 (the same guide, the whole-scene upscale, P1): a surface-sized bucketed target may declare "scale": [n, d]
// (1 <= n < d <= 8, one scale a program; a transparency target takes its owner's): it is drawn under the scene's card at
// n/d (scaledSceneCard: round(item * n / d) a side, bucketed, the content at the allocation's bottom left), its passes
// packed with that card and drawn with its triangle. Backward compatible: a program without the key draws exactly as
// before.
// 70 (the same guide, P2.1: DLSS in the frame): an upscale step {"name", "upscale": "dlss", "colour", "depth",
// "motion", "out", "jitter" (at most 32 entries), "ngx_jitter_sign"} with an empty pack (DLSS Quality from a scaled target's colour, depth
// and motion into an unscaled surface-sized target's RGBA16F colour, made with load/store; Vulkan with DLSS only, the
// frame's reason otherwise); its jitter (Halton (2, 3)) on the listed float members of every pass drawing a scaled
// target; a core member prev_<name>, the previous accepted frame's value of the member <name>. The NGX bridge is
// version 3 (the evaluate's subrect bases). Backward compatible: a program without them draws exactly as before.
// 71 (the same guide, P2.2: the motion pass): the core member u_upscale_jitter (vec2), this frame's NDC jitter on a
//    pass drawing the scaled scene of a program with an upscale step, zero elsewhere (the motion pass's current pixel).
// 72 (the same guide, P2.3): the upscale step's optional "bias", a scaled one-sample target's R16F/R32F/R8
//    attachment handed to DLSS as its current-colour bias mask (the NGX bridge is version 4).
// 73 (the same guide, P2.3 as built): 72's bias is gone (DLSS's current models ignore the current-colour bias mask:
//    the SDK guide 3.15, measured bit-identical), the NGX bridge back to version 3; ``u_upscale_jitter`` carries the
//    frame's jitter on every pass of a program with an upscale step, so the card's passes after it can read the
//    scaled scene's depth at its unjittered places.
// 74 (the same guide, P3): NGX's initialisation off the frame (its own thread from a device's first upscale step;
//    every NGX call under one process lock the render thread only tries), the card lifted by a bilinear blit and the
//    scene unjittered until DLSS is ready or where it fails; stage_control's upscale_wait_ready and upscale_lift_only;
//    upscale_state() (each device's hold, the frames lifted and evaluated).
// 75 (the same guide, P3's row): an upscale step's "quality" ("quality", the default, or "balanced": DLSS's
//    feature at that quality; the program's scaled target holds its scale); the description reports it. NGX starts on
//    every device the core made together (at the first request, at upscale_prepare(), or at a device's creation while
//    NGX is in use or wanted); each frame chooses DLSS or the lift before its jitter is packed.
// 76 (the same guide, P3's availability): the hosts' device state carries "dlss" ({available, why}, "pending"
//    until it answers): NGX's requirements on the device's physical device, no initialisation, asked on a thread of its
//    own from the first device made on it, kept for the process (not NVIDIA: unavailable at once); the NGX bridge at
//    version 4 (srpss_ngx_requirements).
// 77: 76's check moved off the device's creation (the GUI thread): the probe thread, "pending" until it answers.
// 78: the probe answers after an initialisation already running on its GPU (NGX Ready 2 s from a prepared device's
//    start, not 3.4: the two no longer queue on NGX's lock).
// 79 (the same guide, P4): FSR as the upscale step's other method ("upscale": "fsr", its "camera": "<pass>.<member>"
//    projection read each frame for FFX's near, far and field; inputs copied to (0, 0) where the content sits lower in
//    its allocation, the output copied back); "ngx_jitter_sign" renamed "jitter_sign" (the method's); one hold per
//    (device, method), FSR's initialisation a warm context on its own thread; the probe answers "dlss" and "fsr" (the
//    hosts' device state carries both); upscale_prepare(method); upscale_state's devices name their method.
// 80 (SideDefects, the frames(n) deadline): host_frames and host_read take deadline_s (default 60 s a frame); a frame
//    past it wedges the hidden host (RuntimeError naming the frame and its render-thread step; later calls refuse but
//    close and host_state, whose "wedged" names it; close leaks the render thread, window, render control and device).
// 81: host_phase_stamps, host_take_phase_stamps and monotonic_ns: the window's frame phases stamped
//    in C++ on the render thread (phase_stamps.h), on the clock time.perf_counter_ns reads.
// 82 (Docs/Historical_Work/Vulkan_Waste_Audit.md, 21 Dec): a prefilter step may name the "deepest" level its cube is read at (the
//    levels past it are made once an allocation, not every record); a mesh may be declared "weld": true (its different
//    vertices once, drawn by their places in the order sent: a corner several triangles share is worked on once or
//    twice, not once each; the passes count its vertices as sent). Without a key: a run whose passes all draw nothing
//    is not opened once its target was cleared, a capture's depth is made only while a pass reads it, and a defocus
//    step's gather draws only the tiles its layer's light can reach (Vulkan; stage_control's defocus_gather_whole is
//    the whole-frame gather). A run on a multisampled target resolves only what is read before the target's next run
//    (resolve_every_run: all of it). Backward compatible: the pixels are the same.
// 83 (Docs/Tasks/Design/N4_h_Shadows.md, N4.h's depth map; Vulkan only): a target with "colour": [] and "depth": true holds
//    a D32F alone (an explicit size, exact, one sample; cleared at its first run's begin); a sampler's optional "compare"
//    (less, less_equal, greater, greater_equal) over a single-sampled target's "<target>.depth", read by a
//    sampler2DShadow (checked against the pack's SPIR-V both ways); a pass's depth "bias": [constant, slope]; the device
//    fact d32f_linear_filter. Backward compatible: a program without them draws exactly as before.
// 84 (Docs/Tasks/Design/N4_h_Shadows.md, 22 Dec): a schema names up to 1024 fields (256 before: Waveform's record was
//    full). Backward compatible: nothing else changes.
// 85 (Docs/Guides/Upscalers_DLSS_FSR.md, 22 Dec): a target with a "scale" is allocated at its content's exact size (a
//    bucket before), so both upscalers read every input from its image's first row: DLSS broke the picture on a base of 21
//    or 32 rows, and FSR copied its three inputs. Python's scene pixels for a scaled scene follow (card_geometry).
// 86 (Docs/Tasks/Design/N6_7_Mesh.md, 22 Dec; Vulkan only): a geometry pass may carry a mesh stage and a task stage as
//    SPIR-V after its vertex packs ("mesh_shader": {"groups": [x, y, z], "task": bool}), drawn in the vertex stage's
//    place where the device has VK_EXT_mesh_shader; elsewhere the pass draws its vertex form. mesh_shader_counts().
//    Backward compatible: a program without one draws exactly as before.
// 87 (Docs/Tasks/Design/N6_1_Surface.md, 22 Dec): a program may leave up to 64 of its record's fields unread (16 before: Neon
//    Lake without its rain leaves the rain's fields as well). Backward compatible: nothing else changes.
// 88 (Docs/Tasks/SideDefects.md, Concrete Rain's freeze, 23 Dec): vulkan_keep_window_devices(most): a closed window's
//    or hidden host's device rests for the next one (the product) instead of being destroyed, which waited for the
//    driver's own background compiles; "earlier_windows" in a device's facts. A warm unit's bound counts only time without a compile.
//    The core's shader file is written only when something was compiled, and both files start again above 64 MB. A
//    device's slow end names its steps in the log. Warm units compile on up to three prime threads of the job service,
//    each with a queue on which nothing is submitted: the graphics family's, or another family's where that one has none
//    to spare (AMD's and Intel's usually has one in all; their uploads stay in the frame). "prime_queues" and
//    "prime_queue_family" in a device's facts; stage_control's device_with_one_graphics_queue (harness only).
// 89 (Docs/Historical_Work/NativeCoreOneBuild.md step 1, 24 Dec): an upscaler's feature (FSR's context) is made once the card's
//    size has held for 250 ms, not at every step of a resize; until then the scene is lifted, and the method takes over
//    in a fade of 12 records (shaders/upscale_fade.comp, Vulkan only). One that was refused is not asked for again at
//    that size. A card that rests records again until its upscaled picture is whole. upscale_state()'s "made",
//    "refusals" and "refused"; upscale_steps() and stage_control's upscale_refuse_feature (harness only). Backward
//    compatible: a program without an upscale step draws exactly as before.
// 90 (Docs/Historical_Work/NativeCoreOneBuild.md step 3, 26 Dec): a list of extensions that fails refuses the instance or the
//    device with its reason, on Windows as on Linux, and one that grew between its two calls is asked again;
//    vulkan_extension_list_failures(failures, incomplete) (harness only). Backward compatible: a list that answers makes
//    the same instance and the same device.
// 91 (Docs/Historical_Work/NativeCoreOneBuild.md steps 4 to 6, 26 Dec): runtime_info()'s "limits", every limit both sides name
//    under Python's name. upscale_availability(physical_device), the upscalers' probe asked alone; a host's device state
//    carries physical_device instead of the answer (dlss, fsr). A Vulkan timer's slot is read once its frame's fence
//    was waited for (its state's read_edges; gpu_timer_ring_simulation(..., frames_in_flight, read_edges) and stale).
//    A storage that could not be made is latched as every other failure, and what lasts is tried once a minute after
//    the first retries (content_latch_simulation). upscale_state()'s "view_generations" and "view_same_image".
//    Backward compatible for a program.
// 92 (Docs/Historical_Work/NativeCoreOneBuild.md step 7, 26 Dec): every pipeline goes through one door and is noted as a recipe:
//    take_pipeline_notes, pipelines_in_flight, pipelines_state, pipeline_recipe_facts, shader_code_name,
//    core_shader_names, pipeline_head; composite_label names what an item draws. A list of recipes is compiled in a
//    process with only a device (prepare_open, prepare_recipe, prepare_close) or by a running window's compile threads
//    (recipe_list_submit, recipe_list_state, recipe_list_drop; a job service's state has "lists"). A mesh pass's
//    pipeline is made ahead as every other's. pipeline_salt and pipeline_door_self_test (harness) take
//    pipeline_prime_probe's place. A device's facts have spirv_capabilities. Backward compatible for a program.
// 93 (Docs/Historical_Work/NativeCoreOneBuild.md step 7's audit, 26 Dec): an entry of a list of recipes is (key, recipe, packs) in
//    recipe_list_submit and prepare_recipe, refused when its bytes are not its key's; a recipe that is not made like a
//    pipeline, or says of its shaders what their code does not, is skipped. A list compiles on a QRhi that keeps no
//    file. A field's pipelines are told under a later label too. prepare_open(null_backend) (harness only). Backward
//    compatible for a program.
// 94 (Docs/Audits/Code_Audit_Native_Core_2026-12-24.md findings 6 and 7, 26 Dec): what the core records in a frame is
//    counted where it is recorded, always on (frame_work.h): host_work_counts(handle) gives a window's frames with
//    work, the last of them, their totals and each surface's and backdrop's share. The order of the counts is part of
//    this number (rendering/native/frame_work.py NAMES). A mode's settings are held as names, shapes and numbers, each
//    number's place in the blocks found once for a program (mode_program.h SettingPlaces); composite_mode_program and
//    composite_mode_settings return the number of the held names and shapes, and composite_mode_numbers(handle, shape,
//    doubles) gives new numbers under them: no text, no check of the program, and only what changed is written. A build
//    that failed is tried again for a number only when a build reads it (a storage buffer's size, a defocus step's
//    level). A list given for a draw's number is refused (it drew nothing). Backward compatible for a program.
//    And a device is made and ended under a lock with NGX's start, questions, features and end, and no upscaler starts
//    before the windows of a start have their devices (upscalers.h UpscaleDriverScope; Docs/Guides/Upscalers_DLSS_FSR.md).
// 95 (Docs/Tasks/Design/N6_7_Mesh.md, "What a mesh pass may ask for", 26 Dec): a mesh pass may stand alone (no vertex
//    pack; refused by name on a device without mesh shaders) and no ordinary pipeline or bindings are made beside a
//    mesh form that is drawn. "mesh_shader" takes "depth_first" (the same mesh stage without a fragment stage first,
//    the colours then where the depth is equal; its gl_Position must be invariant) and "per_triangle" (the names its
//    mesh stage hands over once a triangle, checked against the shaders' reflection). Its task and mesh stages may read
//    textures, made ready for those stages. stage_control's time_scene_run_parts times a run's passes on Vulkan too, a
//    depth-only first run as the part "run_depth". DLSS is refused where the device was made without an extension NGX
//    asks for, with the extension's name (upscalers.h). Backward compatible for a program.
// 96 (Docs/Tasks/Performance.md, "Upscalers that do not save", 26 Dec): on Vulkan too a mode's surface, and a scene target
//    of one sample whose clears are one colour of 0s and 1s, is cleared by its first run's pass instead of by a draw over
//    its whole allocation (targets.h rule B; scene_targets.h scenePassClearColour; scene_target_pass_clear(program, packs,
//    samples, opengl) answers Vulkan's rule unless asked for OpenGL's). An upscale step's out may be a target no pass
//    drew into before it, when the step writes all of it (one attachment, no depth). Backward compatible for a program.
// 97 (Docs/Guides/Upscalers_DLSS_FSR.md, "DLSS's models", 27 Dec): an upscale step's "model", the letter of the DLSS model
//    its feature is made with (NGX's render preset hint; absent: the library's own choice, as before). Another model is
//    another feature. One the library does not have draws with its own choice; upscale_state()'s "dlss_model" {"asked",
//    "runs"} says what the last feature was asked for and what the library says it runs. upscaler_benchmark(..., model).
//    The NGX bridge is version 5. Backward compatible for a program. Beside it two of Vulkan's rules the layer named:
//    a texture that a run's vertices and fragments both sample is made ready for both (takeSharedReads), and the device
//    asks for VK_KHR_compute_shader_derivatives, which FSR's shaders use.
// 98 (Docs/Audits/Code_Audit_Native_Core_2026-12-24.md, section 3, 27 Dec): a mode's texture or field given as bytes of
//    256 KB or more is lent, not copied: the core holds a reference to the bytes, which never change, its upload reads
//    from them, and the reference goes back on the interface's thread (module.cpp PyBytesOwner). composite_content_status
//    ends with a 25th value: whether the program handed over last has drawn a frame. count_scene_passes counts a run of
//    mesh draws inside their own commands, its fragments and samples alone; a run that draws both kinds has no counts
//    (gpu_timer.h). stage_control takes device_without_upscaler_extensions and skip_mesh_reads_ready (harness only).
//    Backward compatible for a program.
// 99 (Docs/Tasks/Performance.md, section 8.W, 27 Dec): mode_shaders_ahead(packs) unpacks a program's shaders on the
//    caller's thread, without the interpreter's lock, before the program is given; composite_mode_program takes them from
//    there (mode_program.h ShadersAhead). Backward compatible for a program.
// 100 (Docs/Tasks/DeadCode.md box 6, 28 Dec): what only the deleted compositor needed is gone. The core fills no
//    u_viewport_origin_px, u_quick_item_coords, u_border_width or u_item_from_frag any more, a mode's card has no
//    "border_width", and Spectrum's block no u_playing: a pack baked before this one is refused by the member's name.
// 101 (Docs/Tasks/DeadCode.md box 7, 28 Dec): what only checks, tools and tests ask for stands in sources of its own
//    (*_harness.cpp, harness_switches.h); every entry keeps its name. stage_control loses defocus_sprites_no_fill, which
//    nobody set, and the OpenGL diagnosis of the defocus draws (time_defocus_draws, flush_defocus_*,
//    declare_defocus_external, disable_defocus_compute_tracking) with composite_live's seven counts of it.
//    scene_target_next_allocation takes a third argument, anchored. Backward compatible for a program.
// 102 (native/core/shaders/defocus_rule.glsl; the inner ring of a bubble a little out of focus, 29 Dec): the defocus
//    gather takes the circles between its fine and its wide taps by 32 taps of their own, and a highlight disc stands
//    where its texel's light is; nothing out of focus, nothing changed. The two messages Qt's own filter hides are
//    excused only where Qt6Gui made the call (validation_message(id, text) says one in our name). A window's registry
//    entry leaves with the registry: composite_live's "window_registries". Backward compatible for a program.
// 103: composite_set resume_mix, a Vulkan composite's one frozen picture during private playback resume.
// 104 (Docs/Architecture/Player_Window.md, 2 Jan 2027): window_frame_attach(window, grip, corner) puts the hook on a
//    window that draws its own title bar over Windows' real styles (window_frame.h); window_frame_button,
//    window_frame_sizable, window_frame_detach. A composite gives its window's pixels only while the window's ratio is
//    still the one they were read at. Harness only: window_frames_live, window_frame_client, window_frame_hit. Backward
//    compatible for a program.
#define SRPSS_NATIVE_CORE_ABI 104
