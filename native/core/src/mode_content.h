// Generic mode content (Current_Plan.md item 8b, N2.9): a Visualizer mode drawn by the core from data alone, so a new
// mode, or a port of a 2D mode (N5), needs no per-mode C++ and no module build while it is iterated. The Python renderer
// and the core draw the same shader file.
//
// A mode is four things Python owns (Docs/Reference/Transitions.md, "Where a mode's work lives on the native core"):
// - its simulation, in the engine worker, publishing a fixed-layout frame record per frame (native_schema.py);
// - its schema, the record's table, handed over when the stream is bound (mode_schema.h RuntimeSchema): the reader admits
//   the mode's slots by it and the record's fields are packed by name;
// - its program: one or more full-target passes (ModePass), each a fragment pack (the product's .qsb, baked by
//   tools/regen_qrc.py's baker, handed over as bytes) and a blend;
// - its settings (every Settings- and mode-derived value, resolved in Python from the spec, by name) and its card (the
//   item as shown: ModeCard, resolved by Python from the presentation and the composite's geometry).
//
// The product fullscreen shaders' shape (lead's decision on audit N29 M5, binding; N4.a widened it to the fullscreen
// transitions and Bubble's samplers): a pass declares
// - one std140 block of its own, any name (`OscilloscopeDraw`, `DevCurveDraw`, `CrossfadePass`, ...), at any binding
//   but 17;
// - optionally the conventions block (`SrpssConventions`, binding 17: fragPixel gives the target's pixel on every
//   backend);
// - optionally one vec2 input at location 0, filled by its NAME from the core's triangle (shaders/mode.vert), the same on
//   every backend (N4.a):
//   - `v_uv`: the Visualizer quad's uv (rendering/quick/visualizer/render_contract.py: x right, y DOWN from the
//     target's top row; the 2D modes);
//   - `vUv`: the item quad's uv (rendering/gl_programs/item_quad.py: x right, y UP, 1 at the target's top row; the
//     fullscreen transitions, which sample their pictures at (vUv.x, 1 - vUv.y));
//   the core's triangle carries both at each vertex (exact values) and a pass's pipeline reads the one it names, so the
//   pass sees the Python quad's convention without a matrix or a uniform; any other input is refused;
// - optionally combined image samplers (`sampler2D` only), each bound BY NAME in the program's declaration to a texture
//   the item holds, with its sampler state declared beside it (PassSampler, N4.a: the sampling primitive); an unbound,
//   unknown or doubly bound sampler is refused, as is one at binding 17 or at its block's binding;
// - one vec4 output at location 0.
// Anything else is refused: a separate texture or sampler, storage, a push constant, a second block of its own.
// Sampling an earlier pass, depth, more targets or compute are primitives with their own C++ and harness.
//
// The textures (N4.a): an item holds up to kMaxModeTextures named textures (ModeTexture), each uploaded from pixels
// Python holds (RGBA8, rows top first; ABI 33: or RGBA16F half floats, ModeTextureFormat) and owned by the core: the
// GUI thread stores the image (a new generation); the
// render thread takes it at the item's sync and uploads it once, at the next record, into a QRhiTexture the content
// owns (mips generated on the GPU when the texture asks for them), then drops the core's copy. Nothing is uploaded
// again at rest. A replaced image of the same size and mips is uploaded into the same QRhiTexture; another size
// recreates it in place (Qt's bindings follow its generation). A removed texture's QRhiTexture is released on the render
// thread at the next record (the retire path) and the pipelines that bound it are rebuilt; every texture goes with the
// content (the node's destruction, on the render thread, the QRhi alive). A content made again (a new node, another
// QRhi) has no copy to upload from: the texture is reported lost and the item draws nothing until its owner sends the
// image again. Counted process-wide (modeTextureCounts) so a lifecycle proof sees every texture and copy released.
//
// The upload's two forms (N3.8, D9 as built, job_service.h): on a Vulkan device with a job service the render thread
// only hands the image to an upload job (the job owns the pixels; its output is a texture of the job's QRhi), and the
// content imports the job's output into Qt's QRhi (createFrom) once it is published; everywhere else (OpenGL, no second
// queue, a failed job, the harness control in_frame) the upload is recorded in the frame as above. The item's textures
// commit together: one record swaps every changed texture, only once every changed texture's job is done or failed;
// until then the textures held are drawn. A replaced job output goes to the window's retire list (surfaces.h), released
// once Qt's frames that sampled it completed. A superseded image cancels its job. A texture found lost is an edge to the
// owner (item_notifier.h), not only a state entry.
//
// One rule fills the block, by member name, from exactly one of three sources:
// 1. the core's conventions (kModeCoreMembers, one table for every mode: what the Python renderers compute per frame
//    from the card and the target: the item's sizes and quarter turns, the dpr, the fade, the border width, the maps
//    from the target's pixel to the window's and to the item, the target's pixels);
// 2. the mode's settings (packed when they change, never per frame);
// 3. the record's fields (packed per accepted frame; a field fits a member only exactly: recordFieldFits).
// A setting or a record field no pass declares is refused (unknown); a setting or field that names a core member, or a
// setting that names a record field, is refused (one owner per member); a member none of the three fills is refused
// (unfilled). The checks run when the program, the schema and the settings meet (at bind, program and settings), so a
// mode whose data does not match its shaders never draws zeros. A program whose members the core and the record fill
// alone draws with no settings at all (audit L5). ABI 37 (N4.i): a setting named "<member>@<pass>" fills that member of
// that one pass over the unscoped setting of the member (the motion trails' ghosts: one pass a ghost, one pack, each at
// its own moment); its pass must declare the member, and the member's owner rules are the unscoped name's.
// ABI 37 (N4.i): a pass on the core's triangle into a scene target may declare "viewport": "allocation" (drawn over the
// target's whole allocation, as Python draws its post passes; default "content"); an attachment a pass masks
// ("write": false) may be left unwritten by its shader; a compute entry may be triggered by "draw" (every record that
// draws the passes), the one compute a still admits.
//
// The passes (ModeContent): the surface's target is cleared by a draw (targets.h rule B), then every pass draws one
// triangle over the whole target, in order, blended as it says (PassBlend): replace, alpha (straight alpha over:
// Spectrum's), premultiplied, add (light added, the target's alpha kept). The conventions block is bound only to a pass
// that declares it. A pass whose textures are not all uploaded (missing, or lost) is not drawn: the target is cleared
// and the state says which texture it waits for.
//
// The stream, the admission, the retire job, the refused-frame rule and the failure latch are the shared ones
// (stream_source.h). Nothing at rest: the surface records only when a frame was accepted or dropped, or the program, the
// settings, the card or a texture changed; a texture is uploaded once per image.
//
// Stills (N5.7a, D7 point 1: the background layer's photo): an item set as a still draws with no stream. Its frame is
// its textures, its settings and its card, so its program is checked against an empty schema (no record: every member
// is the core's or a setting, else unfilled) and a stream is refused while it is one (and the still while a stream is
// bound). It records only when one of those changed, and only when what it draws changed: a record that only hands a
// new image to its upload job (the picture drawn is still the old front until the item's textures commit) keeps the
// frame the target holds and records no pass (TextureReport::stillKept), so the layer's texture changes exactly once
// per photo, at the commit's record (the frame edge the latch publishes at). At rest nothing is recorded.
//
// Scene targets (N3.1, D14; scene_targets.h): a program may declare up to kMaxSceneTargets targets beside its passes
// ({"passes": [...], "targets": [...]}), and a pass names the target it draws into ("target"; the surface without it).
// A pass on a scene target writes outputs at locations 0..n-1 for the target's n colour attachments, each with its own
// write mask and blend ("attachments": [{"write", "blend"}], default: every attachment with the pass's blend; differing
// states need per-attachment blending: N3.4, read from the core's device facts, post_stages.h perTargetBlendReal), may
// test and write the target's depth ("depth": {"test", "write"}) and
// write gl_FragDepth (only into a target with depth). A capture step ({"name", "capture": <target>}, an empty pack) ends
// the target's pass, copies its colour and nearest window depth into the target's capture (Python's
// SceneTarget.background()) and the next pass on the target loads it again. A sampler reads a target's attachment by
// "<target>.<attachment>" (its resolve when multisampled), "<target>.depth", "<target>.capture_colour" or
// "<target>.capture_depth" (never an attachment of the pass's own target), with no mips. The passes are recorded in
// order, one render pass per run of passes on the same target; a target is cleared by a draw at its first run of a
// record, and the surface is opened (and cleared) once at least. A pass on a scene target draws over its content
// viewport (scene_targets.h contentViewport); its v_uv and vUv are the surface's for a surface-sized target and the
// target's own for an explicit size, and u_target_px is its target's content size.
//
// Meshes and buffers (N3.2, D15; mesh_buffers.h): a pass may bring its own vertex stage ("vertex": true, its pack after
// the fragment's; a batched pass's draw-parameters pack after that) and its geometry: "topology" (triangles or
// triangle_strip; points refused), "vertices" (a number, "mesh", or a name the record or the settings fill), "instances"
// (likewise; 0 draws nothing), "first_vertex", "mesh" (its per-vertex inputs: an item's mesh or the built-in "quad"),
// "instance_from" (per-instance inputs, step rate 1: a mesh's instance stream or an instance stream), "storage"
// ([{"name": the shader's buffer block, "stream": a storage stream}], read only), "cull" (none, back, front),
// "front_face" (ccw, cw, or a name choosing between two pipelines built ahead: 0 ccw, 1 cw), "indirect" (an indirect
// stream, with "draw_count"), "batches" (a u32 array field of {first, count} pairs, with "batch_count": D15 point 6) and
// "blend" as a full declaration ({"color": [op, src, dst], "alpha": [...]}) beside the presets. The vertex stage's inputs
// bind by name to the mesh's and the instance source's attributes; its outputs carry the fragment's inputs by location.
// Its block is the pass's own (the same block in both stages when both declare it), and it may read the conventions
// block, samplers and storage. The program declares its streams ({"streams": [...]}: a record field each), and (ABI 26)
// the record's fields it reads nowhere ({"unread": [...]}: a stage the program leaves out reads them, as the
// Oscilloscope's Glow 0 program leaves the bloom strength; any other unread field is refused). Every block of
// the content (the passes', the conventions, the clears', the captures', the nearest resolves') lives in one block arena
// given as dynamic offsets; firstInstance is always 0. The core member uMatrix (item pixels, the item's own unrotated
// coordinates, to the drawn target's clip space, corrected once: conventions.h rule 1) is filled for a pass with its own
// vertex stage; on the core's triangle it stays zeros (nothing reads it there).
//
// Compute passes (N3.3, D16; compute_passes.h): a program may declare storage buffers and images ({"buffers": [...],
// "images": [...]}) and compute entries in its pass list ({"name", "compute": true, "trigger": "frame" or {"field"},
// "groups": [x, y, z] or {"over": a resource}, "bindings": [{"name": the shader's buffer block or image, "buffer" |
// "image" | "stream" | "mesh": the resource, "access": read, write or read_write}], "samplers"?: [...]}, one compute pack
// each). An entry is recorded at its place as its own QRhi compute pass, outside any render pass, only when its trigger
// has new work (a re-record for the card, the settings, a texture or a harness readback dispatches nothing). A draw reads
// a storage buffer as storage ("storage": [{"name", "stream": the buffer}]), per instance ("instance_from") or as its
// indirect commands ("indirect"), and an image through a sampler naming it (sampler2D, or sampler3D for a 3D image).
// Every count a draw or a dispatch reads over a storage buffer is checked against that buffer; a named group count is a
// record u32 under an at_most rule (or a setting); groups past the device's limit are not dispatched. The content owns
// the storage (ModeStorage); it survives a pipeline rebuild and a new program that declares it the same way, and each
// entry declared again by name keeps its history over it (fresh is per entry: checkpoint audit 5 M2). A content
// made again finds its storage gone: it is made zeroed, the entries dispatch fresh, and the owner is told once through
// the lost edge with the names "state:<resource>" (NativeMode.on_state_lost). A still draws no compute.
//
// Stages (N3.4, D17; post_stages.h): transparency and post-processing, each data in the program and absent unless
// declared (a program without it holds no object of it and records nothing of it):
// - a transparency target ({"name", "transparency": {"of": <scene target>, "borrow": [...]}}, scene_targets.h): its
//   passes are the mode's, drawn into its accumulation (location 0), coverage (1) and borrowed attachments (2..), the
//   core fixing the blends of the first two (ONE, ONE; ONE, ONE_MINUS_SRC_COLOR), depth tested against the owner's
//   loaded depth (less unless declared) and never written. Each such pass ships its sorted pack after its others
//   ("sorted": true): drawn into the owner, premultiplied over, where the device gate does not admit the stage. A
//   resolve step ({"name", "transparency_resolve": <target>, "alpha"?: "coverage" | "keep"}, an empty pack) composites
//   it onto the owner's colour 0, per sample when multisampled; it follows every pass on the target, and nothing samples
//   the owner between them;
// - a bloom step ({"name", "bloom": "<target>.<attachment>"}, an empty pack): its chain from the attachment (its resolve
//   when multisampled), its glow read by a later sampler as "<step>.glow";
// - N5.2c: an environment step ({"name", "environment": <an item texture>, "size": [w, h]}, an empty pack, before every
//   pass that reads it): N4.j's photo environment (post_stages.h), read by a later sampler as "<step>.environment" with
//   mips; drawn once per photo;
// - a composite step ({"name", "composite": overlay | overlay_glow | opaque_glow | opaque (N5.2c: no glow), "scene": "<target>.<attachment>",
//   "glow"?: "<bloom step>.glow", "scene_frame"?: "window"}, an empty pack): a pass on the surface whose fragment is the
//   core's, its block filled by the one rule (u_target_px, u_fade, u_scene_item and u_scene_from_target the core's;
//   u_bloom_strength and u_hdr_exposure the record's or the settings'), its blend the form's (overlay: alpha;
//   overlay_glow: premultiplied; opaque_glow: replace). ABI 29: "scene_frame": "window" says the mode's Python scene is
//   drawn through Quick's window, unturned (a SceneTarget given the physical frame, not orient_visualizer_scene_frame's:
//   the Oscilloscope, which turns at the vertex), so under a turned card its scene target stays in the window's frame
//   (sceneAnchor) and the composite turns each surface pixel into it; without it a turned card's bloom or composite is
//   refused (M3, fail closed: Python's turned Scene3D frame is not built). ABI 35: "scene_frame": "oriented" says the
//   mode's Python scene is drawn in the content's orientation (orient_visualizer_scene_frame: Waveform's SceneTarget of
//   the oriented frame, the composite turning its texels into Quick's window): under a turned card the scene target is
//   Python's own of the oriented frame (the card's scene_oriented, bucketed) and the composite reads Python's
//   sceneTexel (the card's scene_from_window through window_from_target, less the oriented origin); a turned card
//   without the card's oriented rect is refused;
// - a defocus step ({"name", "defocus": <mips target>, "onto": <scene target>}, an empty pack): the layer's mips, the
//   clip, the gather and the highlight sprites; its block (u_defocus_radius, u_defocus_highlight, u_defocus_level) filled
//   by the one rule. The read level is at most post_stages.h defocusReadLevelCap of the layer's allocation (its chain's
//   last level less two; a deeper
//   one is the content's failure, latched, with its reason); the run that draws the gather and the sprites is followed
//   by targets.h chainShaderReads (the layer is read in two shader stages of one pass).
// A device that does not admit the transparency stage (post_stages.h transparencyGate) leaves the transparency target
// dormant and draws its passes' sorted packs; the fallback is noted once in the targets' state. A program whose passes
// write attachments with differing states is refused where per-attachment blending is not real (the core's device facts,
// never QRhi's flag): the mode-level fallback, Python's to log. A record of a program with stages is timed on the render
// thread (composite_live's stage_records_timed, stage_record_ns).
#pragma once

#include "compute_passes.h"
#include "cube_prefilter.h"
#include "scene_upscale.h"
#include "field_recipe.h"
#include "mesh_buffers.h"
#include "mesh_shader_pass.h"
#include "mode_schema.h"
#include "packet_reader.h"
#include "post_stages.h"
#include "program_blocks.h"
#include "scene_targets.h"
#include "stream_source.h"
#include "surfaces.h"
#include "rhi_owned.h"

#include <QtCore/QByteArray>
#include <QtCore/QHash>
#include <QtCore/QPointF>
#include <QtCore/QJsonObject>
#include <QtCore/QList>
#include <QtCore/QSharedPointer>
#include <QtCore/QSize>
#include <QtCore/QString>
#include <QtCore/QStringList>
#include <rhi/qrhi.h>
#include <rhi/qshader.h>

#include <memory>

namespace srpss_core {

// ABI 33 (N5.4): Waveform's program (7 compute entries and about 15 draws, 28 with its continuation draws as passes of
// their own; Current_Plan.md N5.4's reading); 16 at ABI 32, 8 before N3.1. A pass's two mesh names are bits of a quint64
// (missingMeshMask: 2 * 28 bits).
// ABI 42 (N5.6): 48, Extruded Bubble's program (its cube's face passes, the prefilter and the check among them)
// with room. ABI 65: 128, sized for the planned primitives on top of Extruded Bubble's 48 (N4.h's shadows, N6.1's
// surface field, N6.3's smoke, N6.8's frost, N4.k's shafts: about 71; Docs/Tasks/Design/N4_h_Shadows.md); the
// missing-mesh mask is a bit set of this size (PassMask), so the limit is the only number.
constexpr int kMaxModePasses = 128;
constexpr int kPassMaskWords = (kMaxModePasses + 63) / 64;
static_assert(kPassMaskWords * 64 >= kMaxModePasses, "every pass has its bit");
// A bit a pass, as wide as the pass limit. Words of its own, not std::bitset: the core imports no STL DLL, and
// bitset's checked set() imports msvcp140's out-of-range thrower (the import check refuses that module).
struct PassMask {
    quint64 words[kPassMaskWords] = {};
    void set(int pass) { words[pass / 64] |= quint64(1) << (pass % 64); }
    bool test(int pass) const { return (words[pass / 64] >> (pass % 64)) & 1; }
    bool none() const
    {
        for (quint64 word : words) {
            if (word != 0)
                return false;
        }
        return true;
    }
    bool operator==(const PassMask &other) const
    {
        for (int i = 0; i < kPassMaskWords; ++i) {
            if (words[i] != other.words[i])
                return false;
        }
        return true;
    }
    bool operator!=(const PassMask &other) const { return !(*this == other); }
};
constexpr int kMaxModeUnread = 64; // ABI 26, 87: the record fields a program may leave unread

struct ModeCard;
class ItemNotifier;
class JobService;
class UploadJob;
class PrimeBatch; // pipeline_prime.h (ABI 59)
class WindowSurfaces;

// The core's conventions: the members the core fills for every mode (name, components) and each one's values, on its
// own row (audit N29 round 2, L6: a row is never filled by a separate list that zero-fills what it does not name).
struct ModeCoreMember
{
    const char *name;
    int components;
    bool fromCard;   // false: the core's own (a constant, or the target's pixels)
    void (*values)(const ModeCard &card, const QSize &target, double *out); // `components` numbers into `out`
};
extern const ModeCoreMember kModeCoreMembers[];
extern const int kModeCoreMemberCount;
bool isModeCoreMember(const QByteArray &name);

// The item as shown, resolved by Python (rendering/native/mode.py mode_card).
struct ModeCard
{
    bool valid = false;
    int quarters = 0;
    double itemSize[2] = {};
    double orientedSize[2] = {};
    double dpr = 1.0;
    double contentFade = 1.0;
    double borderWidth = 0.0;
    double windowFromTarget[6] = {};
    double itemFromWindow[6] = {};
    // ABI 28: Python's item_pixel_rect in the target's pixels (left, top, width, height; top-first rows), when given.
    bool hasSceneItem = false;
    double sceneItem[4] = {};
    // ABI 35: under a turned card, Python's oriented scene frame (orient_visualizer_scene_frame), when given: the item's
    // cover in the oriented virtual viewport (item_pixel_rect of the oriented frame: left, bottom, width, height; y up),
    // and the window's pixel (Quick's framebuffer, y up, continuous) to that viewport's (target.py sceneTexel before
    // uOrigin: the output viewport turned back; rows x, y). Both or neither.
    bool hasSceneOriented = false;
    double sceneOriented[4] = {};
    double sceneFromWindow[6] = {};
    // Derived, never JSON: the program draws its scene in the content's orientation (its composite steps declare
    // "scene_frame": "oriented"), set on the card the composite's members are packed under (packFrame).
    bool orientedFrame = false;

    static bool fromJson(const QByteArray &json, ModeCard *out, QString *error);
    QJsonObject toJson() const;
    bool operator==(const ModeCard &other) const;
    bool operator!=(const ModeCard &other) const { return !(*this == other); }
};

// The core member's numbers for this card and target (false: the member is not a core member, or its row has no
// values: never zeros for a name it does not know).
bool modeCoreValues(const QByteArray &name, const ModeCard &card, const QSize &target, double *out, int *count);

// ABI 27: the item's cover in a target's pixels from the card alone (left, top, width, height; top-first rows): Python's
// item_pixel_rect, where its SceneTarget starts. Zeros without a card. The core member u_scene_item and the bloom
// step's first downsample read it (mode_content.cpp).
void sceneItemRect(const ModeCard &card, double out[4]);

struct ModeProgram;
// ABI 28 (checkpoint audit 10, H1; the lead's decision (a)): Python's SceneTarget geometry for a program with a
// composite step (Python's SceneTarget). Its scene targets of the surface's size take Python's own geometry: the
// item's pixel at the content's bottom left, the content the 64-pixel bucket of the item's cover (Python's allocation).
// A pass's light past the item's right and top edges then lands in the target as it does in Python's allocation slack,
// and nothing lands left of or below the item. `sceneCard` is the card those passes draw under (window_from_target
// moved to the target's pixels; scene_item the item's place in it); `sceneSize` is the content. ABI 29: under a turned
// card of a program whose composite declares the window's frame, the target is Python's own in the window's frame
// (Python's SceneTarget of the physical frame: the item's window rect, from scene_item through window_from_target, its
// bottom-left pixel at the content's bottom left, the content the bucket of the item's window size, window_from_target
// a translation and a row flip); the scene_frame_surface control anchors it in the surface's frame instead (what
// lifting M3's refusal without the turn would draw). Returns false, with the card and the surface as they are, for a
// program without a composite step, a card without the item's rect, a turned card of a program without the window's
// frame (refused at the pack: M3), or the bloom_at_target_origin control.
bool sceneAnchor(const ModeProgram &program, const ModeCard &card, const QSize &surface, ModeCard *sceneCard,
                 QSize *sceneSize);
// ABI 69 (Docs/Guides/Upscalers_DLSS_FSR.md): the scene's card at the program's scale (ModeProgram::sceneScale, n/d of its
// scaled targets): the content round(item * n / d) a side (half up), which is its allocation too (ABI 85); its
// window map takes the scaled content exactly onto the scene's (each axis by its own ratio), so the core's
// triangle reads the same item uv. False (nothing scaled) without a scaled target or a scene content.
bool scaledSceneCard(const ModeProgram &program, const ModeCard &sceneCard, const QSize &sceneSize, ModeCard *scaledCard,
                     QSize *scaledSize);

// ABI 29: the item's cover in the window's pixels (left, bottom, width, height; y up: Python's item_pixel_rect), from
// the card's scene_item through its window_from_target (exact: a signed permutation with whole offsets). Zeros without
// a card's rect.
void sceneWindowRect(const ModeCard &card, double out[4]);

// N3.1: Additive (ONE, ONE on every channel) for the light attachments (EB's emission, Bubble's ambient light).
enum class PassBlend { Replace = 0, Alpha = 1, Premultiplied = 2, Add = 3, Additive = 4 };
bool parsePassBlend(const QString &text, PassBlend *out);
QString passBlendName(PassBlend blend);

// The vec2 a pass reads at location 0 (by its name, the header): none, the Visualizer quad's (v_uv, y down) or the item
// quad's (vUv, y up).
enum class PassUv { None = 0, Down = 1, Up = 2 };
QString passUvName(PassUv uv);
// The uv a fragment on the core's full-target triangle reads, by its inputs' names (the last named one, as a checked
// pass's uv): Up selects mode_up.vert's triangle, anything else mode.vert's. The one answer of the core's build and of
// the OpenGL warmer's pairing (gl_warm.cpp), so a warmed program is the program a record links.
PassUv fragmentUv(const QShaderDescription &fragment);

// ABI 61 (8.W, the Waveform floor cache: the floor's eight maps and its cache's four): every device's per-stage
// minimum (OpenGL's 16 texture units, Vulkan's maxPerStageDescriptorSamplers 16). Was 8.
constexpr int kMaxPassSamplers = 16;
constexpr int kMaxModeTextures = 8;
constexpr int kMaxTextureSide = 16384;

// A sampler's state, declared beside it (N4.a): the filter (min and mag), the wrap (both axes) and the mip filter
// (none: the base level only).
enum class SamplerFilter { Nearest = 0, Linear = 1 };
enum class SamplerWrap { Clamp = 0, Repeat = 1, Mirror = 2 };
enum class SamplerMips { None = 0, Nearest = 1, Linear = 2 };
// ABI 83 (N4.h): a comparing sampler (a sampler2DShadow over a single-sampled scene target's depth): what it answers is
// how much of its texels hold "reference <compare> stored". None: an ordinary read.
enum class SamplerCompare { None = 0, Less = 1, LessOrEqual = 2, Greater = 3, GreaterOrEqual = 4 };

// One combined image sampler of a pass, bound by name to a texture of the item.
struct PassSampler
{
    QByteArray name;      // the shader's sampler2D
    QByteArray texture;   // the item's texture it reads (ModeTexture::name)
    int binding = -1;     // reflected from the pack
    SamplerFilter filter = SamplerFilter::Linear;
    SamplerWrap wrap = SamplerWrap::Clamp;
    SamplerMips mips = SamplerMips::None;
    int stages = 0;       // N3.2: QRhiShaderResourceBinding::StageFlags the pass's stages read it in (0: the fragment)
    int dimensions = 2;   // N3.3: 3 for a sampler3D (it reads a 3D storage image)
    SamplerCompare compare = SamplerCompare::None; // ABI 83

    QJsonObject toJson() const;
};

// N3.1: one colour attachment's write mask and blend in a pass.
struct PassOutput
{
    bool write = true;
    PassBlend blend = PassBlend::Alpha;
    bool custom = false;                            // N3.2: a full declaration (customBlend) in place of `blend`
    QRhiGraphicsPipeline::TargetBlend customBlend;
};

// N3.2 (D15 point 1): a pass's geometry.
enum class PassTopology { Triangles = 0, TriangleStrip = 1 };
enum class PassCull { None = 0, Back = 1, Front = 2 };

// A vertex stage's input, bound by name at the build to its mesh's or its instance source's attribute.
struct PassInput
{
    QByteArray name;
    int location = 0;
    int components = 0;
};

// A storage block of the pass's stages bound by name to a storage stream (read only).
struct PassStorage
{
    QByteArray name;      // the shader's buffer block
    QByteArray stream;
    int binding = -1;     // reflected
    int stages = 0;       // QRhiShaderResourceBinding::StageFlags
};

// N3.1: a pass's depth test (none: the depth is neither tested nor written).
enum class DepthTest { None = 0, Never, Less, Equal, LessOrEqual, Greater, NotEqual, GreaterOrEqual, Always };
bool parseDepthTest(const QString &text, DepthTest *out);
QString depthTestName(DepthTest test);

// ABI 70 (the whole-scene upscale, P2.1): one entry of an upscale step's "jitter": `sign` times the frame's jitter (NDC,
// per axis) added to floats `x` and `y` of `member` in every pass drawing a scaled target (a mat4's column-major floats).
struct UpscaleJitter
{
    QByteArray member;
    int x = 0;
    int y = 1;
    double sign = 1.0;
};

struct ModePass
{
    QByteArray name;
    PassBlend blend = PassBlend::Alpha;
    QShader fragment;
    BlockLayout block;        // the pass's own block (not valid: the pass declares none)
    bool conventions = false; // the pass declares SrpssConventions
    PassUv uv = PassUv::None; // the quad uv the pass reads at location 0
    QList<PassSampler> samplers;
    // N3.1 (scene targets): the target it draws into (-1: the surface), or the target a capture step copies.
    int target = -1;
    bool capture = false;     // a capture step (no fragment, no block, no samplers)
    quint8 colourReads[kMaxSceneTargets] = {}; // ABI 82: the colour attachments of each target it reads, a bit each
    QList<PassOutput> outputs; // one per colour attachment of its target (the surface: one, the pass's blend)
    DepthTest depthTest = DepthTest::None;
    bool depthWrite = false;
    int depthBias = 0;        // ABI 83: the pipeline's constant depth bias (the depth format's own steps) and its slope's
    float depthSlopeBias = 0.0f;
    bool fragDepth = false;   // the fragment writes gl_FragDepth
    // N3.2 (D15): its own vertex stage and geometry (mode_content.h's header, mesh_buffers.h).
    bool customBlend = false;                        // "blend" was a full declaration
    QRhiGraphicsPipeline::TargetBlend blendState;    // its state (customBlend)
    QShader vertex;                                  // invalid: the core's triangle (N2.9 to N3.1)
    bool readsVertexIndex = false;                   // ABI 82: it reads gl_VertexIndex (never over a welded mesh)
    QShader vertexDrawParameters;                    // a batched pass's draw-parameters pack (D15 point 6)
    int blockStages = 0;                             // the stages that declare the pass's block (0: the fragment)
    int conventionsStages = 0;                       // the stages that declare SrpssConventions (0: the fragment)
    PassTopology topology = PassTopology::Triangles;
    DrawCount vertices;                              // a number, "mesh", or a name
    DrawCount instances;                             // a number (1 by default) or a name; 0 draws nothing
    quint32 firstVertex = 0;
    QByteArray mesh;                                 // per-vertex inputs (an item's mesh or "quad")
    QByteArray instanceFrom;                         // per-instance inputs (a mesh's instance stream, or a stream)
    QList<PassInput> inputs;                         // the vertex stage's, reflected
    QList<PassStorage> storage;
    PassCull cull = PassCull::None;
    bool frontClockwise = false;                     // the fixed front face (cw), when no selector
    DrawCount frontSelector;                         // a name choosing ccw (0) or cw (1) per record
    QByteArray indirect;                             // an indirect stream (empty: a direct draw)
    DrawCount drawCount;                             // its commands drawn
    QByteArray batches;                              // a batched draw's u32 {first, count} pairs (D15 point 6)
    DrawCount batchCount;                            // how many batches the record holds
    // N3.3 (D16): a compute entry (its pack is `computeShader`; no fragment, no target).
    bool compute = false;
    QShader computeShader;
    ComputeTrigger trigger;
    DrawCount groups[3];                             // each a number or a name (record u32 under at_most, or a setting)
    QByteArray groupsOver;                           // or the extent of this resource over the local size
    QList<ComputeBinding> computeBindings;
    quint32 localSize[3] = { 1, 1, 1 };              // reflected
    int computeMemberOffset = -1;                    // u_srpss_compute's offset in its block (-1: not declared)
    QByteArray readback;                             // ABI 42: a "once" check entry's results buffer, read once
    // ABI 42 (N5.6): "when": a record u32 scalar; at a record whose field is 0 the entry records nothing (a pass
    // draws nothing in its run; a defocus step makes none of its passes). The program puts it
    // on every entry of work that may be absent (the near layer's passes and its defocus step at zero shells).
    QByteArray when;
    // N3.4 (D17): a stage entry (post_stages.h). A resolve's `target` is the owner and `stageSource` the transparency
    // target; a bloom's `stageSource` and `stageAttachment` its source (`target` -1: it has its own); a defocus's
    // `target` the onto target and `stageSource` the layer; a composite is a surface pass with the core's fragment.
    StageKind stage = StageKind::None;
    int stageSource = -1;
    int stageAttachment = -1;
    bool coverageAlpha = true;                       // a resolve: alpha ONE (an overlay's coverage), else ZERO (kept)
    CompositeForm compositeForm = CompositeForm::Overlay;
    bool sceneFrameWindow = false;                   // ABI 29: a composite's "scene_frame": "window"
    bool sceneFrameOriented = false;                 // ABI 35: a composite's "scene_frame": "oriented"
    bool compositeShafts = false;                    // ABI 48: an overlay_glow composite's "shafts" (light shafts)
    bool compositeGlow = false;                      // ABI 48: whether a composite reads a bloom step's glow
    // A pass on a transparency target: its sorted pack and its outputs on the owner (the fallback, D17 choice D).
    QShader sorted;
    QList<PassOutput> sortedOutputs;
    // N5.2c: an environment step's item texture and size (its one sampler, "uPhoto", names the texture so the program
    // waits for it as for any texture it samples).
    QByteArray environmentSource;
    QSize environmentSize;
    // ABI 37 (N4.i): "viewport": "allocation", a pass on the core's triangle drawn over its scene target's whole
    // allocation (Python's post passes over the SceneTarget's allocation: the trails' edges).
    bool allocationViewport = false;
    // ABI 42 (N5.6, the scene probe): a pass into a cube target draws its face ("face": 0..5; -1 for any other pass),
    // and a prefilter step ({"name", "prefilter": <cube target>}, an empty pack) makes the cube's levels
    // (cube_prefilter.h), its `target` the cube.
    int face = -1;
    bool prefilter = false;
    // ABI 82: the deepest level any pass reads ("deepest"): the levels past it are made once an allocation, so nothing
    // holds what was never written, and not again. Absent (`prefilterEvery`): every level, every record.
    bool prefilterEvery = true;
    DrawCount prefilterDeepest;
    // ABI 49 (N5.3): a depth-clear entry ({"name", "clear_depth": <target>}, an empty pack) clears its target's depth to
    // the far value (every sample, the whole texture) with colour kept: the next run on the target (the draw pass the
    // parse requires right after it) begins on the target's depth-clearing render target. Its `target` the target.
    bool depthClear = false;
    // ABI 49 (N5.3): an overlay or overlay_glow composite's "fade": "none": its u_fade is a constant 1 (the program's
    // own passes carry the content fade, so the composite does not apply it again).
    bool compositeFadeNone = false;
    // ABI 66 (Small_Changes box 2.2): "shading_rate": "2x1" and so on, a coarse per-draw fragment shading rate (VRS),
    // applied where the device supports it at the pass's sample count; empty: 1x1.
    QSize shadingRate;
    // ABI 86 (N6.7, mesh_shader_pass.h): "mesh_shader": {"groups": [x, y, z], "task": bool} on a geometry pass: a mesh
    // stage (and a task stage) as SPIR-V after its vertex packs, drawing `groups` workgroups (numbers or names, as a
    // compute entry's) in the vertex stage's place where the device has mesh shaders.
    QByteArray meshStage;
    QByteArray taskStage;
    MeshStageInfo meshInfo;
    MeshStageInfo taskInfo;
    // ABI 70 (the whole-scene upscale, P2.1): an upscale step ({"name", "upscale": "dlss", "colour": "<t>.<a>", "depth":
    // "<t>.depth", "motion": "<m>.<a>", "out": "<o>.<a>", "jitter": [[member, x, y, sign], ...], "ngx_jitter_sign":
    // [sx, sy]}, an empty pack): DLSS from the scaled scene (t and m scaled targets of one sample, t with depth) into
    // the out (an unscaled surface-sized target of one sample, RGBA16F, made with load/store), recorded outside any run
    // (scene_upscale.h). `target` is the out's target; "ngx_jitter_sign" the signs the jitter reaches NGX with (render
    // pixels; default 1, 1).
    bool upscale = false;
    int upscaleColour = -1;
    int upscaleColourAttachment = -1;
    int upscaleMotion = -1;
    int upscaleMotionAttachment = -1;
    int upscaleOutAttachment = -1;
    QList<UpscaleJitter> upscaleJitter;
    QPointF upscaleJitterSign = QPointF(1.0, 1.0);  // ABI 79: "jitter_sign", the method's (ABI 70's "ngx_jitter_sign")
    int upscaleQuality = 2;                  // ABI 75: NVSDK_NGX_PerfQuality_Value (MaxQuality 2, Balanced 1)
    // ABI 79 (P4): "upscale": "dlss" or "fsr"; FSR's "camera": "<pass>.<member>", an earlier pass's mat4 projection
    // (GL-style or Vulkan-corrected) the camera's near, far and vertical field are read from each frame.
    UpscaleMethod upscaleMethod = UpscaleMethod::Dlss;
    int upscaleCameraPass = -1;
    QByteArray upscaleCameraMember;

    bool ownVertex() const { return vertex.isValid(); }
    bool batched() const { return !batches.isEmpty(); }
    bool meshShader() const { return !meshStage.isEmpty(); } // ABI 86
    // A bloom, defocus or (N5.2c) environment step: recorded outside the runs of passes, with render passes of its own.
    bool stepOfItsOwn() const
    {
        return depthClear                     // ABI 49: no render pass of its own; it marks the next run's begin
            || stage == StageKind::Bloom || stage == StageKind::Defocus || stage == StageKind::Environment
            || prefilter                      // ABI 42
            || upscale;                       // ABI 70
    }
};

// The shader packs one native item's programs unpacked (19 Dec): a preset that turns a stage of its mode on or off
// sends the mode's program again, and QShader::fromSerialized decompresses every pack on the GUI thread (22-28 ms for
// Extruded Bubble's 60-81 packs, 1.4-1.7 MB). Equal bytes are the same shader (a QShader is an implicitly shared
// value). Kept: the shaders its last two programs used, so a mode's variants share theirs; the item's own, so a mode
// left behind (its item renewed, native_route._renew_content) holds none. GUI thread, as the item.
class UnpackedShaders
{
public:
    // One program's parse: the shaders it takes are stamped with it; at its end, those neither it nor the program
    // before it took are let go.
    void beginProgram() { ++m_program; }
    void endProgram();
    QShader shader(const QByteArray &pack);
    qsizetype size() const { return m_shaders.size(); }
    quint64 unpacked() const { return m_unpacked; } // the packs it has decompressed, in all

private:
    struct Entry
    {
        QShader shader;
        quint64 used = 0;
    };
    QHash<QByteArray, Entry> m_shaders;
    quint64 m_program = 0;
    quint64 m_unpacked = 0;
};

// ABI 70: what packFrame adds for the whole-scene upscale. `jitterNdc`: this frame's jitter (NDC) added to the upscale
// step's listed members of every pass drawing a scaled target, their bases first restored from `settings` (the blocks
// keep the settings between their changes: never compounded). `previous`: name -> the bytes that member held in the
// previous accepted frame, for its prev_<name> members (absent: this frame's own, no motion); `current` receives this
// frame's bytes of each such name, before the jitter.
struct PackExtras
{
    QPointF jitterNdc;
    const QList<BlockValues> *settings = nullptr;
    const QHash<QByteArray, QByteArray> *previous = nullptr;
    QHash<QByteArray, QByteArray> *current = nullptr;
};

// What packFrame does in each pass, its names looked up once for a program and a record's layout (planFrame) and never
// in a frame (the waste audit's finding 2, 21 Dec 2026: every pass looked every field and member up by name in every
// frame, 1.1 ms of the render thread in Extruded Bubble). Places only, never values. Made again with a new program or
// schema; the two it was made for are named by its owner.
struct FramePlan
{
    struct FieldStep  // the record's field `field` into the pass's member `member`
    {
        quint32 field = 0;
        int member = -1;
    };
    struct CoreStep   // a core member: `core`'s values, or (null) the pass's own uMatrix (itemClipMatrix)
    {
        const ModeCoreMember *core = nullptr;
        int member = -1;
        bool one = false; // ABI 49: a composite declared "fade": "none" draws its u_fade at a constant 1
    };
    struct PrevStep   // ABI 70: a prev_<name> member, and the name it follows
    {
        int member = -1;
        QByteArray followed;
    };
    struct JitterStep // the upscale step's jitter entry `entry` on the pass's member `member`
    {
        int entry = -1;
        int member = -1;
    };
    struct Pass
    {
        QList<FieldStep> fields;
        QList<CoreStep> core;
        QList<PrevStep> prev;
        QList<JitterStep> jittered; // ABI 70: a scaled pass's members the upscale step's jitter moves
        int jitter = -1;  // ABI 73: its u_upscale_jitter
    };
    struct Followed   // ABI 70: where a followed name's value of this frame is read (the first pass declaring it)
    {
        QByteArray name;
        int pass = -1;
        int member = -1;
    };
    QList<Pass> passes;
    QList<Followed> followed;
};

struct ModeProgram
{
    QList<ModePass> passes;
    // ABI 70: the names a prev_<name> member follows (every one a member of some pass, of the same type and size), and
    // the upscale step's index (-1: none).
    QList<QByteArray> prevNames;
    int upscaleStep = -1;
    QList<TargetDeclaration> targets; // N3.1: its scene targets (reads derived from the samplers and captures)
    QList<StreamDeclaration> streams; // N3.2: its streams (a record field each)
    QList<StorageBufferDeclaration> buffers; // N3.3: its storage buffers
    QList<StorageImageDeclaration> images;   // N3.3: its storage images
    // ABI 26 (N5.1, the Oscilloscope's Glow 0): the record's fields the program reads nowhere ({"unread": [...]}: a
    // stage it leaves out reads them), each a field of the record that no pass, draw or stream reads; any other record
    // field no pass reads is refused as before.
    QList<QByteArray> unread;
    // N3.2: the numbers of the settings the draws name (counts and selectors), set where the settings are admitted.
    QHash<QByteArray, double> drawSettings;
    quint64 generation = 0; // a new program rebuilds the pipelines at the next record

    // The program from its declaration ({"passes": [{"name", "blend", "samplers"?: [{"name", "texture", "filter",
    // "wrap", "mips"}, ...]}, ...]}) and one fragment pack per pass, in order; false with `error` when a pack does not
    // load or a pass declares what a pass may not (the header), or a sampler is unbound, unknown or doubly bound.
    // `unpacked` (19 Dec): an item's unpacked shaders, taken from and kept there (null: every pack unpacked anew).
    static bool fromJson(const QByteArray &json, const QList<QByteArray> &packs, ModeProgram *out, QString *error,
                         UnpackedShaders *unpacked = nullptr);
    bool valid() const { return !passes.isEmpty(); }
    QJsonObject toJson() const;
    bool declares(const QByteArray &member) const;
    // N3.2: whether a draw names `name` (a count or a selector a record field or a setting fills), or a stream reads it.
    bool drawNames(const QByteArray &name) const;
    bool coreReads(const QByteArray &field) const;   // ABI 42: "when", geometry keys
    bool streamReads(const QByteArray &field) const;
    // N3.2: the meshes the passes draw (each once; never the built-in quad). N3.3: and the meshes compute reads.
    QList<QByteArray> drawnMeshes() const;
    // N3.3: the declared storage by name (null: none), and whether any pass is a compute entry.
    const StorageBufferDeclaration *storageBuffer(const QByteArray &name) const;
    const StorageImageDeclaration *storageImage(const QByteArray &name) const;
    bool hasCompute() const;
    // ABI 37 (N4.i): every compute entry (if any) is triggered by "draw" (the one trigger a still admits).
    bool computeOnDrawOnly() const;
    // N3.2: the settings' numbers the draws name, from `settings`.
    QHash<QByteArray, double> drawSettingNumbers(const QJsonObject &settings) const;
    bool needsCard() const;
    // The item's textures the passes sample (each once, in first-use order).
    QList<QByteArray> sampledTextures() const;
    // Why a texture of these mips cannot be sampled by this program (empty: it can): a sampler that reads mips of a
    // texture set without them.
    QString textureFits(const QByteArray &texture, bool mips) const;

    // The one rule (the header) for what is known: `schema` and `settings` may be null (not given yet). False with the
    // reason (unknown, unfilled, a field that does not fit, a name with two owners). `ready`: everything a draw needs
    // is known (settings may be absent when the core and the record fill every member).
    bool check(const frame_abi::Schema *schema, const QJsonObject *settings, bool *ready, QString *error) const;
    // The settings packed into each pass's block (an empty block for a pass without one); refused on a value of the
    // wrong size or with no defined conversion.
    bool packSettings(const QJsonObject &settings, QList<BlockValues> *out, QString *error) const;
    // The places packFrame fills for records of `schema` (check has admitted the two); false with the reason when a field
    // does not fit the member of its name.
    bool planFrame(const frame_abi::Schema &schema, FramePlan *plan, QString *error) const;
    // One frame: the record's fields and the core's members, by `plan` (this program's, for this schema), over the packed
    // settings (`blocks`, one per pass, overwritten in place). Refused (a NaN, a value with no defined conversion) with
    // the reason.
    // N3.1: `passTargets` (one per pass) gives each pass's target content size for its core members (u_target_px);
    // null: `target` for every pass.
    // N3.2: `clipCorrection` (16 floats, column-major; null: none) is the target's correction (conventions.h rule 1) of
    // the uMatrix of a pass with its own vertex stage.
    bool packFrame(const frame_abi::Schema &schema, const FramePlan &plan, const QByteArray &record,
                   const ModeCard &card, const QSize &target, QList<BlockValues> &blocks, QString *error,
                   const QList<QSize> *passTargets = nullptr, const float *clipCorrection = nullptr,
                   const ModeCard *sceneCard = nullptr, const ModeCard *scaledCard = nullptr,
                   const PackExtras *extras = nullptr) const;
    // ABI 28: whether pass `p` draws into a scene target of the surface's size (sceneAnchor's: its card is the scene's).
    bool drawsSurfaceSizedScene(int p) const;
    // ABI 69: whether pass `p` draws into a scaled scene target (its card is scaledSceneCard's).
    bool drawsScaledScene(int p) const;
    // ABI 69: the scale of the program's scaled targets (one a program: its parse), false when none is scaled.
    bool sceneScale(int *num, int *den) const;
    // M3 (checkpoint audit 10): a bloom or composite step under a turned card is refused unless the program's scene is
    // in the window's frame (sceneFrameWindow, ABI 29) or in the content's orientation with the card's oriented rect
    // (sceneFrameOriented, ABI 35); the reason, or empty.
    QString turnedStagesRefusal(const ModeCard &card) const;
    // ABI 29: the program has a composite step and every composite step declares "scene_frame": "window".
    bool sceneFrameWindow() const;
    // ABI 35: the program has a composite step and every composite step declares "scene_frame": "oriented".
    bool sceneFrameOriented() const;
    // N3.1: each pass's target content size for a surface of `surface` pixels (a surface-sized target's is the surface's,
    // or `scene` when given: sceneAnchor's content) under `targets` (the program's own when null: ModeSource::drawnTargets
    // carries the sizes set since), into `out` in place (audit 2, M5: no new list per frame once its capacity holds the
    // passes).
    void passTargetSizes(const QSize &surface, const QList<TargetDeclaration> *targets, QList<QSize> *out,
                         const QSize &scene = QSize(), const QSize &scaledScene = QSize()) const;
};

// GPU-free: what the content uploads for one record (each pass's block bytes), with the same refusals; `facts` names
// each pass's block and which source filled each member.
// N3.2: `clipCorrection` (16 floats, column-major; null: none) is a target's correction of a vertex stage's uMatrix
// (the GPU-free test gives each backend's, as targetCorrection makes it).
bool modeBlocks(const RuntimeSchema &schema, const ModeProgram &program, const QJsonObject &settings,
                const ModeCard &card, const QSize &target, const QByteArray &record, QList<QByteArray> *blocksOut,
                QJsonObject *facts, QString *reason, const float *clipCorrection = nullptr);

int modeContentObjects();

// ABI 33 (N5.4): a mode texture's format: RGBA8 (N4.a: 4 bytes a texel) or RGBA16F (half floats, 8 bytes a texel, in
// the platform's byte order: Waveform's slope map, baked once with a full chain the GPU makes). Uploaded as given (no
// conversion). ABI 35 (the lead's decision of 21 Nov, N5.4: every level chain a sampler reads is the core's box kernel):
// a texture with mips has its level 0 uploaded and its chain made by the box kernel (mip_chain.h; the Python renderer
// runs the same text, rendering/gl_programs/mip_chain.py) in the record that commits it, before any pass samples it,
// on either route (in the frame, or after a job's output is imported); never QRhi's generateMips, whose odd levels are
// the driver's. A device without compute refuses such a texture with its reason (a failure, the owner told).
// ABI 37 (N5.2d): RGBA32F (16 bytes a texel, floats in the platform's byte order: Crumble's motion table, Python's
// GL_RGBA32F keyframes read with texelFetch, never filtered), never with mips (the box kernel is RGBA8 and RGBA16F).
// ABI 43 (N5.2g): R32F (4 bytes a texel, never with mips): a field's output (Capillary Bloom's arrival and extent), made
// by a field recipe (field_recipe.h), sampled linear where the device filters it (storageImageLinearFilter).
// ABI 48 (N5.5): R32F from pixels too (Neon Lake's one-channel heightfield; RGBA32F its two-channel one, b 0 and a 1
// as Python's GL_RG upload leaves them). A linear sampler over either float32 front is refused with the reason where
// the device does not filter it (ModeContent::itemTextureFilterRefusal), as a storage image's is.
enum class ModeTextureFormat { RGBA8 = 0, RGBA16F = 1, RGBA32F = 2, R32F = 3 };
bool parseModeTextureFormat(const QString &text, ModeTextureFormat *out);
QString modeTextureFormatName(ModeTextureFormat format);
QRhiTexture::Format modeTextureRhiFormat(ModeTextureFormat format);
int modeTextureTexelBytes(ModeTextureFormat format);

// Every level's bytes of a mode texture (the base level only without mips): the one count of the core's and the job
// service's textures. rgba8TextureBytes is the RGBA8 form.
qint64 modeTextureBytes(const QSize &size, bool mips, ModeTextureFormat format);
qint64 rgba8TextureBytes(const QSize &size, bool mips);

// N4.a: a texture's pixels as the core holds them until the render thread uploads them (rows top first, tight; ABI 33:
// in its format). Counted while alive (the copies the core holds). N3.8: an upload job owns one until it recorded the
// upload.
struct TextureImage
{
    const QByteArray pixels;
    const QSize size;
    const bool mips = false;
    const ModeTextureFormat format = ModeTextureFormat::RGBA8;

    TextureImage(const QByteArray &pixels, const QSize &size, bool mips,
                 ModeTextureFormat format = ModeTextureFormat::RGBA8);
    ~TextureImage();
    TextureImage(const TextureImage &) = delete;
    TextureImage &operator=(const TextureImage &) = delete;
};

// One named texture of an item, as its source holds it.
struct ModeTexture
{
    QByteArray name;
    quint64 generation = 0;              // a new image (process-wide, never reused)
    QSize size;
    bool mips = false;
    ModeTextureFormat format = ModeTextureFormat::RGBA8; // ABI 33
    bool inFrame = false;                // N3.8, a harness control: the in-frame form where a job service exists
    QSharedPointer<TextureImage> image;  // the core's copy, until the render thread takes it for its upload
    // ABI 43 (N5.2g): a field's output, made from its recipe (field_recipe.h), never from pixels: the recipe (shared by
    // its outputs, which carry one generation), which output this is, and the deadline (ms after its job's submit, 0:
    // none) past which the in-frame form replaces its job. Output 0's `image` holds the pixels of the recipe's input
    // for the job form (null: the in-frame form samples the input's front).
    std::shared_ptr<const FieldRecipe> field;
    int fieldOutput = -1;
    int fieldDeadlineMs = 0;
};

// The content's texture report (render thread writes, any thread reads; N4.a, N3.8).
struct TextureReport
{
    qint64 uploads = 0;          // images committed (in-frame uploads and job outputs swapped in)
    int resident = 0;            // textures the content holds
    QStringList lost;            // lost textures (names, and creation failures with their reason)
    QString route;               // "job": this device has a job service; "in_frame" otherwise
    qint64 inFrameUploads = 0;   // in the frame (OpenGL, no service, the control, a failed job's fallback)
    qint64 jobsSubmitted = 0;
    qint64 jobsCommitted = 0;    // job outputs swapped in
    qint64 jobsFellBack = 0;     // failed jobs whose pixels were uploaded in the frame
    qint64 jobsCancelled = 0;    // superseded, removed or released before they were committed
    qint64 importFailures = 0;   // a published output Qt's QRhi could not import (released, reported lost)
    int jobsPending = 0;         // jobs in flight now
    qint64 retired = 0;          // job outputs handed to the window's retire list
    qint64 rebinds = 0;          // the passes' bindings made again over new texture objects (pipelines kept)
    qint64 builds = 0;           // ABI 48 (N5.5): the content's successful builds (pipelines made); a rebind is not one
    qint64 stillKept = 0;        // N5.7a: a still's records that kept the target (what it draws had not changed)
    qint64 waitingKept = 0;      // records that kept the target's frame while the content waited for textures or meshes
    qint64 warmingKept = 0;      // ABI 53: records that kept the target's frame while the build's pipelines warmed
    // ABI 43 (N5.2g): field recipes handed to jobs, their outputs committed from a job, recipes recorded in the frame
    // (OpenGL, no service, a failed job, the deadline), jobs given way to the in-frame form at their deadline, and
    // recipes the frame could not record (each named lost with its reason).
    qint64 fieldsSubmitted = 0;
    qint64 fieldsCommitted = 0;
    qint64 fieldsInFrame = 0;
    qint64 fieldsPastDeadline = 0;
    qint64 fieldFailures = 0;
};

// One record that changed an image (N3.8's measurement: the render thread's cost per image change): its kind ("submit":
// images handed to jobs; "commit_job": job outputs swapped in; "in_frame": uploads recorded in the frame; joined with
// "+"), the record's CPU time on the render thread and the image bytes it moved.
struct ImageChangeRecord
{
    QString kind;
    qint64 recordNs = 0;
    qint64 bytes = 0;
    qint64 edge = 0;             // the window's frame edge
};

// The process's textures (lifecycle proofs and the destruction barrier's reading): the QRhiTextures the contents hold,
// their bytes (every level), the CPU copies the core holds, and the uploads done.
struct ModeTextureCounts
{
    int textures = 0;
    qint64 textureBytes = 0;
    int images = 0;
    qint64 imageBytes = 0;
    qint64 uploads = 0;
    qint64 chains = 0;           // ABI 35: item textures' mip chains made by the box kernel
    qint64 surfacePassClears = 0; // N5.2h: surfaces cleared by their pass's own clear (OpenGL)
    qint64 surfaceDrawClears = 0; // N5.2h: surfaces cleared by the full-triangle clearing draw
    qint64 scenePassClears = 0;   // N5.2h: scene targets' first runs cleared by their pass's own clear (OpenGL)
    qint64 sceneDrawClears = 0;   // N5.2h: scene targets' first runs cleared by their clearing draw
};
ModeTextureCounts modeTextureCounts();

// The stream, the schema, the program, the settings and the card a generic mode item draws: shared by the item (GUI
// thread) and its node (render thread).
class ModeSource final : public StreamSource
{
public:
    ModeSource();
    ~ModeSource() override;

    // GUI thread. The stream's schema rides on its reader configuration (PacketReaderConfig::runtimeSchema); bind refuses
    // a stream without one, one the program cannot draw (the one rule) and the pause_in_copy hook (the reader harness's
    // and the Spectrum item's).
    // A new program with `settings` (null: the settings given before), checked by the one rule; refused, the drawn
    // program kept, when they do not fit.
    bool setProgram(const ModeProgram &program, const QJsonObject *settings, QString *error);
    bool setSettings(const QJsonObject &settings, QString *error);
    void setCard(const ModeCard &card);
    // N5.7a, GUI thread: the item draws as a still (no stream: the header's "Stills") or not. Refused while a stream is
    // bound, and when the program as it stands cannot be drawn so (the item stays as it was).
    bool setStill(bool still, QString *error);
    // N4.a, GUI thread: a texture's image (RGBA8, `size`, rows top first, tight; `mips`: generated on the GPU), replacing
    // the one of that name; refused for a bad name, size or byte count, more than kMaxModeTextures, or mips the current
    // program samples that this texture lacks. removeTexture: false when there is no such texture. `inFrame` (N3.8, a
    // harness control): upload it in the frame where a job service exists (the measurement both ways).
    // ABI 33: `format` RGBA16F takes half floats (8 bytes a texel).
    bool setTexture(const QByteArray &name, const QByteArray &pixels, const QSize &size, bool mips, QString *error,
                    bool inFrame = false, ModeTextureFormat format = ModeTextureFormat::RGBA8);
    bool removeTexture(const QByteArray &name, QString *error);
    // ABI 43 (N5.2g), GUI thread: a field's outputs (each an item texture named by the recipe, replacing one of that
    // name; one generation for all), made by its recipe: by a job (on a device with a job service, unless `inFrame`),
    // from `pixels` (RGBA8 of `size`, rows top first, tight: the recipe's input photo; empty: none, or the in-frame form
    // only), or in the frame from the input's front. `deadlineMs` (0 to kMaxFieldDeadlineMs; 0: none): past it the job
    // gives way to the in-frame form at the next record. Refused for a bad recipe, deadline or byte count, more than
    // kMaxModeTextures, or an output the current program samples with mips.
    bool setField(const std::shared_ptr<const FieldRecipe> &recipe, const QByteArray &pixels, const QSize &size,
                  bool inFrame, int deadlineMs, QString *error);
    // N3.2 (D15 point 2), GUI thread: a mesh (makeModeMesh's declaration and bytes), replacing the one of that name;
    // refused for a bad name, declaration or byte count, or more than kMaxModeMeshes. removeMesh: false when there is
    // none of that name.
    bool setMesh(const QByteArray &name, const QByteArray &declaration, const QByteArray &vertices,
                 const QByteArray &instances, QString *error);
    bool removeMesh(const QByteArray &name, QString *error);

    // N3.8: the item's notifier (the job thread's frame request, the lost edge); the item attaches it.
    const std::shared_ptr<ItemNotifier> &notifier() const { return m_notifier; }

    // Render thread, at the item's sync. True when the surface must record.
    bool sync();

    // Render thread, while recording.
    const ModeProgram &drawnProgram() const { return m_drawnProgram; }
    const QList<BlockValues> &drawnSettings() const { return m_drawnSettings; }
    const RuntimeSchema *drawnSchema() const { return m_drawnSchema.data(); }
    // N3.2 audit 4 H1: the drawn schema, shared with what is built from it (the streams point into its fields).
    const QSharedPointer<const RuntimeSchema> &drawnSchemaShared() const { return m_drawnSchema; }
    bool drawnStill() const { return m_drawnStill; }
    const ModeCard &drawnCard() const { return m_drawnCard; }
    bool drawnReady() const { return m_drawnReady; }
    QString drawnWaiting() const { return m_drawnWaiting; }
    quint64 drawnGeneration() const { return m_takenGeneration; }
    // Everything a build reads but the card (the content's latch key, round 2 L4: a fade's card steps retry nothing).
    quint64 drawnBuildGeneration() const { return m_drawnBuildGeneration; }
    const QList<ModeTexture> &drawnTextures() const { return m_drawnTextures; }
    // The image of the drawn texture `name` (its core copy moves to the caller; null when it was taken before).
    QSharedPointer<TextureImage> takeTextureImage(const QByteArray &name);
    // N3.2: the drawn meshes, and the bytes of the drawn mesh `name` (they move to the caller; null when taken before).
    const QList<ModeMesh> &drawnMeshes() const { return m_drawnMeshes; }
    QSharedPointer<MeshImage> takeMeshImage(const QByteArray &name);
    // N3.2: the content's meshes, streams and arena as built (render thread, at a build or a mesh change only; never
    // per record: N3.1 audit's lesson), and the meshes found lost.
    void noteMeshBuffers(const QJsonObject &state);
    // Render thread: a record, with what it drew from (made once a program, a shared copy here).
    void noteRecorded(bool drawn, const QString &reason, const QJsonObject &facts);
    // The content's texture report (render thread writes, any thread reads).
    void noteTextures(const TextureReport &report);
    // N3.8: a record that changed an image (the last kImageChangeRecords are kept).
    void noteImageChange(const ImageChangeRecord &record);
    // N3.8: textures newly found lost: the owner's edge (queued to the GUI thread).
    void texturesLost(const QStringList &names);
    // ABI 43 (N5.2g): textures committed by a record (their new images drawn from it on): the owner's ready edge
    // (queued to the GUI thread; NativeMode.on_textures_ready), once per committing record.
    void texturesReady(const QStringList &names);
    // ABI 43, render thread: a field job with a deadline is in flight (sync then records at every frame, until it is not).
    void setFieldsWaiting(bool waiting) { m_fieldsWaiting.storeRelaxed(waiting ? 1 : 0); }
    // ABI 53 (step 6, audit H1), render thread: a warming record asks for the warm-up's next record. The item's
    // update() is queued (ItemNotifier::requestFrame, the coalesced wake a publication makes; never the frame pacer, the
    // swap interval or vsync) and the next sync records (nothing else changed, so without the flag it would not). The
    // record decides when it asks (ModeContent::record): never while a playing stream brings a new frame every record.
    void askWarmRecord();
    // Diagnostic only, GUI thread: finish queued pipelines in an existing record and permit that record to draw.
    // ABI 57: newly consumed texture/field generations select their existing canonical in-frame preparation path;
    // bytes and explicit inFrame flags stay unchanged. Previously submitted jobs retain their normal lifecycle.
    // Default off, owned by this source. Changing policy requests no frame, generation change or texture readback.
    void setDiagnosticWarmAll(bool enabled) { m_diagnosticWarmAll.storeRelease(enabled ? 1 : 0); }
    // Render thread: consulted only for queued warm work or a new resource generation; state queries may read it too.
    bool diagnosticWarmAll() const { return m_diagnosticWarmAll.loadAcquire() != 0; }
    static constexpr int kImageChangeRecords = 64;

    // N3.1, GUI thread: an explicit-size target's size (Bubble's ambient target follows its card) with no new program:
    // the allocation follows at the next record (the pipelines kept). Refused for a target the program does not
    // declare with an explicit size, or a size outside 1 to 16384.
    bool setTargetSize(const QByteArray &name, const QSize &size, QString *error);
    // Render thread: the drawn program's targets with the sizes set since.
    const QList<TargetDeclaration> &drawnTargets() const { return m_drawnTargets; }

    // N3.1, harness: a readback of every scene target's readable textures at the next record (GUI thread; the caller
    // asks the item for a frame), and its pixels once QRhi completed it (any thread; taken once).
    void requestTargetRead();
    quint64 targetReadRequests() const { return m_targetReads.loadAcquire(); }
    void setTargetReadback(const std::shared_ptr<SceneReadback> &readback);
    bool takeTargetPixels(QList<SceneTargetPixels> *out);
    // N3.1: the scene targets' state (render thread writes it when it changed; the state's "scene_targets", made into
    // JSON only when the state is asked for: audit 2, M5).
    void noteTargets(const SceneTargetsState &state);

    // N3.3, GUI thread: a storage image's size ([w, h] or [w, h, d]) with no new program (Waveform's fog grid follows
    // its surface): the image is made again at the next record. Refused for an image the program does not declare or
    // a size outside its bounds.
    bool setImageSize(const QByteArray &name, const int *size, QString *error);
    // Render thread: the drawn program's images with the sizes set since.
    const QList<StorageImageDeclaration> &drawnImages() const { return m_drawnImages; }
    // N3.3, render thread: whether a content of this source held storage before (a content made again finds it lost).
    bool storageHeld() const { return m_storageHeld.loadRelaxed() != 0; }
    void setStorageHeld(bool held) { m_storageHeld.storeRelaxed(held ? 1 : 0); }
    // N3.3, harness: a readback of every storage buffer and image at the next record (GUI thread; the caller asks the
    // item for a frame), and its bytes once QRhi completed it (any thread; taken once). The record it rides on
    // dispatches nothing (no new work).
    void requestStorageRead();
    // ABI 42 (D3, geometry_arena.h), GUI thread: the geometry arena's mapping name (the activation's; empty: none). The
    // render thread opens it at its next record and keeps its own view (geometryArenaSerial changes with each name).
    void setGeometryArena(const QByteArray &name);
    quint64 geometryArenaSerial() const { return m_geometryArenaSerial.loadAcquire(); }
    QByteArray geometryArenaName() const;
    // ABI 42 (N5.6), render thread: a check entry's readback started (held here: the source outlives the content and
    // QRhi's completion), and its report once taken (the state's "check").
    void noteCheck(const QJsonObject &report);
    quint64 storageReadRequests() const { return m_storageReads.loadAcquire(); }
    void setStorageReadback(const std::shared_ptr<StorageReadback> &readback);
    bool takeStoragePixels(QList<StoragePixels> *out);
    // N3.9 (ABI 58), a display move's GPU-held history (Extruded Bubble's drift). GUI thread: a capture of every storage
    // buffer at the next record (its own slot, never the harness readback's; the caller asks the item for a frame); its
    // state ("none", "pending", "landed"); the move's carry, which hands this source's landed capture to `target` as
    // the seed its next storage sync puts over the buffers of the same name and size before any pass, or withdraws the
    // target's seed when nothing landed (returns the buffers handed over). The bytes never leave the core.
    void requestStorageCapture();
    QString storageCaptureState() const;
    int carryStorageTo(ModeSource *target);
    void withdrawStorageSeed();
    // Render thread: the capture served at a record, and the seed taken once the drawn program declares a buffer it
    // holds (null: none, or none of its buffers is declared yet: it waits for the program that declares them).
    quint64 storageCaptureRequests() const { return m_storageCaptures.loadAcquire(); }
    void setStorageCapture(const std::shared_ptr<StorageReadback> &capture, quint64 served);
    bool storageSeedPending() const { return m_storageSeedPending.loadAcquire() != 0; }
    std::shared_ptr<StorageReadback> takeStorageSeedFor(const QList<StorageBufferDeclaration> &declared);
    void noteStorageSeeded(int buffers);
    // N3.3: the storage's state and the device's compute facts (render thread, at an edge only).
    void noteStorage(const QJsonObject &state);

    static int liveSources();

protected:
    bool acceptStream(const PacketReaderConfig &config, QString *error) override;
    void streamUnbound() override;
    void stateInto(QJsonObject &o) const override;
    QJsonObject recordedFacts() const override { return m_recordedFacts; }

private:
    bool admit(const ModeProgram &program, const QSharedPointer<const RuntimeSchema> &schema,
               const QJsonObject *settings, QList<BlockValues> *packed, bool *ready, QString *error) const;

    // Under m_mutex.
    QSharedPointer<const RuntimeSchema> m_schema; // the current stream's
    bool m_still = false;                       // N5.7a: drawn with no stream
    ModeProgram m_program;
    QJsonObject m_settings;
    bool m_hasSettings = false;
    QList<BlockValues> m_packedSettings;
    bool m_ready = false;
    ModeCard m_card;
    QList<ModeTexture> m_textures;              // N4.a: the item's textures, their images until taken
    QList<TargetDeclaration> m_targetSizes;     // N3.1: explicit sizes set since the program (name and size only)
    QList<ModeMesh> m_meshes;                   // N3.2: the item's meshes, their bytes until taken
    QList<StorageImageDeclaration> m_imageSizes; // N3.3: sizes set since the program (name and size only)
    quint64 m_generation = 0;                   // a stream, program, settings, card or texture change
    quint64 m_buildGeneration = 0;              // the same but the card

    // Render thread.
    quint64 m_takenGeneration = 0;
    quint64 m_drawnBuildGeneration = 0;
    ModeProgram m_drawnProgram;
    QList<BlockValues> m_drawnSettings;
    QSharedPointer<const RuntimeSchema> m_drawnSchema;
    bool m_drawnStill = false;
    ModeCard m_drawnCard;
    bool m_drawnReady = false;
    QString m_drawnWaiting;
    QList<ModeTexture> m_drawnTextures;
    QList<TargetDeclaration> m_drawnTargets;    // N3.1
    QList<ModeMesh> m_drawnMeshes;              // N3.2
    QList<StorageImageDeclaration> m_drawnImages; // N3.3
    quint64 m_takenJobsFinished = 0;            // N3.8: the notifier's count at the last sync
    QAtomicInteger<int> m_storageHeld { 0 };    // N3.3
    QAtomicInteger<int> m_fieldsWaiting { 0 };  // ABI 43
    bool m_warmRecordAsked = false;             // ABI 53 (H1): render thread only (the record sets, the sync takes)
    QAtomicInteger<int> m_diagnosticWarmAll { 0 }; // diagnostic policy; no load in the resting record path

    const std::shared_ptr<ItemNotifier> m_notifier;

    QJsonObject m_recordedFacts;                // the last noted record's, under m_reportMutex
    mutable QMutex m_textureReportMutex;        // guards the texture report
    TextureReport m_textureReport;
    QList<ImageChangeRecord> m_imageChanges;
    SceneTargetsState m_targetsState;           // N3.1, under m_textureReportMutex
    std::shared_ptr<SceneReadback> m_targetReadback; // N3.1, under m_textureReportMutex
    QAtomicInteger<quint64> m_targetReads { 0 };
    QJsonObject m_meshBuffersState;             // N3.2, under m_textureReportMutex
    QJsonObject m_storageState;                 // N3.3, under m_textureReportMutex
    std::shared_ptr<StorageReadback> m_storageReadback; // N3.3, under m_textureReportMutex
    QAtomicInteger<quint64> m_storageReads { 0 };
    std::shared_ptr<StorageReadback> m_storageCapture; // N3.9, under m_textureReportMutex
    QAtomicInteger<quint64> m_storageCaptures { 0 };   // requested
    QAtomicInteger<quint64> m_storageCapturesServed { 0 };
    std::shared_ptr<StorageReadback> m_storageSeed;    // N3.9, under m_textureReportMutex
    QAtomicInteger<int> m_storageSeedPending { 0 };
    QAtomicInteger<quint64> m_storageCarries { 0 };     // carries that handed buffers here
    QAtomicInteger<quint64> m_storageSeedsApplied { 0 };
    QAtomicInteger<quint64> m_storageSeedBuffers { 0 };
    QByteArray m_geometryArenaName;             // ABI 42, under m_textureReportMutex
    QJsonObject m_checkState;                   // ABI 42, under m_textureReportMutex
    QAtomicInteger<quint64> m_geometryArenaSerial { 0 };
};

class ModeContent final : public SurfaceContent
{
public:
    // `registry`: the window's (its frame edges and retire list, N3.8); null only in a content with no window.
    ModeContent(std::shared_ptr<ModeSource> source, std::shared_ptr<WindowSurfaces> registry);
    ~ModeContent() override;

    bool keepsTarget(QRhi *rhi, ColorTarget &target) override;
    bool record(QRhi *rhi, QRhiCommandBuffer *cb, ColorTarget &target, QString *error) override;
    bool holdsFrame(const ColorTarget &target) const override;
    bool keptTargetLastRecord() const override { return m_keptTarget; }
    void release() override;
    int liveResources() const override;

private:
    struct Resources;
    // N4.a: one texture of the item (render thread), by name: the front the passes bind, and N3.8's candidate for the
    // drawn image (a job in flight, or the pixels for the in-frame form) until the item's textures commit.
    struct GpuTexture
    {
        QByteArray name;                     // empty: a free slot
        quint64 generation = 0;              // the image the front holds
        RhiOwned<QRhiTexture> texture; // the front: Qt's own texture, or its import of a job's output
        qint64 bytes = 0;
        std::shared_ptr<JobService> frontService; // an imported front: its output's service and id
        quint64 frontOutput = 0;
        QList<QByteArray> fieldPipelines;    // ABI 93: a field's front: what made it, by its keys (pipeline_door.h)
        quint64 candidate = 0;               // the image the candidate carries (0: none)
        std::shared_ptr<UploadJob> job;      // a job in flight for it
        std::shared_ptr<JobService> jobService;
        QSharedPointer<TextureImage> pixels; // or its pixels, for the in-frame form at the commit
        // ABI 35: a front with mips: its chain's bindings (made with the front) and whether its levels are still to be
        // made (the record that committed it makes them, before any pass).
        MipChain chain;
        bool chainPending = false;
        // ABI 43 (N5.2g): the candidate is a field's output (its recipe and output index; its job shared with the
        // recipe's other outputs), the clock (jobClockNs) past which its job gives way to the in-frame form (0: none),
        // and whether the in-frame form records it at the commit.
        std::shared_ptr<const FieldRecipe> field;
        int fieldOutput = -1;
        qint64 fieldDeadlineNs = 0;
        bool fieldInFrame = false;
    };

    bool ensure(QRhi *rhi, ColorTarget &target, bool withPasses, QString *error);
    // ABI 53 (step 6, N3.6 Lifetime): the build's queued pipeline creates (WarmUnit), run at the records after it: at
    // least one a record, more while the record's units stay under kWarmRecordBudgetNs (a cache's hits), so a cold
    // compile runs one a record and a warm cache's program draws within a frame or two. An ordinary record that ran a
    // unit draws nothing: it keeps the target's frame, as a waiting content does, or clears it when it holds none.
    // A unit that fails is the build's failure (released and latched as one). Explicit diagnostic warm-all or a target
    // readback finishes them in its record, which may then draw. Stale: a stage's
    // pipelines went under the queue (PostStages::pipelineReleases), the build released for the record to make again.
    // The next warming record (audit H1): a still, or a stream whose record brought no frame accepted since the previous
    // record or whose frame is not a playing one (paused, at rest: none follows), asks for it (warmAsksNextRecord,
    // ModeSource::askWarmRecord); a playing stream's records come with its frames and ask for nothing, so the
    // Visualizer's cadence is untouched. The chain is bounded by the build's unit count.
    // ABI 59 (pipeline_prime.h): a build on a device with a job service first primes its units on the job thread; the
    // warm step creates a unit only once its prime ended (Primed, or no twin: Skipped, Failed, Abandoned), or in-frame
    // after kPrimeWaitNs of waiting on it while the job thread compiled nothing (ABI 88). Waiting: the record's first
    // unit is still priming, nothing ran; the prime's end asks for the next record (the notifier), so a waiting record
    // asks for none.
    enum class Warm { Idle, Ran, Failed, Stale, Waiting };
    // `all` starts with the target-readback request; queued work folds the source's diagnostic policy into it once.
    // The record uses that same sampled decision to allow drawing after the completed units, without another load.
    Warm warmStep(QRhi *rhi, const ColorTarget &target, bool &all, QString *error);
    void noteWarm();
    // ABI 59: the build's units submitted to the job service as one batch (render thread, at the build's end; nothing
    // for OpenGL or a device without a job queue); the batch released (the build goes, or every unit was created); and
    // whether the unit must wait for its prime (counting the build's primed, skipped, waited and fallen-back units).
    void queuePrimes(QRhi *rhi);
    void dropPrimes();
    bool primeHolds(qsizetype unit);
    // The passes' bindings over current objects, the pipelines kept; false: build everything again. A mesh-only edge
    // retargets only compute SRBs that read meshes; graphics binds its current vertex buffers per draw.
    bool rebindResources(bool meshesOnly);
    bool geometryInputLayout(int index, QRhiVertexInputLayout *input, bool *meshBound, bool *instanceBound,
                             QString *reason) const;
    bool geometryLayoutsHold() const;
    // N4.a, N3.1: the texture a sampler reads: an item texture's front, or a scene target's ("<target>.<attachment>").
    QRhiTexture *samplerTexture(const QByteArray &name) const;
    // ABI 48 (N5.5): why a declared linear sampler may not filter the item texture it names on this device (its front
    // of 32-bit floats, RGBA32F or R32F, where storageImageLinearFilter says no); empty when it may. build() refuses the
    // program with it and passBindings() binds nothing over such a front (a replacement rebinds through build()).
    QString itemTextureFilterRefusal(QRhi *rhi, const ModePass &pass, const PassSampler &sampler) const;
    // N3.1: a pass's bindings (its block, the conventions, its samplers; a capture's block and sources), in build()'s order.
    bool passBindings(const Resources &r, int index, QList<QRhiShaderResourceBinding> *out) const;
    // D14 point 10: a nearest resolve's bindings (its block, the conventions, the multisampled source).
    bool nearestBindings(const Resources &r, int target, int slot, QList<QRhiShaderResourceBinding> *out) const;
    // D14 point 10: after a run of passes on `target` ending at pass `last`, the nearest resolves a later pass reads (or
    // the readback, after the target's last run).
    void recordNearest(QRhiCommandBuffer *cb, int target, int last, bool readback);
    // N3.1: the program's targets at this surface's size, allocated (every step, until N3.6 spaces them); false with the
    // reason (the content's failure).
    bool syncTargets(QRhi *rhi, const ColorTarget &target, QString *error);
    // N3.1: the passes, the captures and the surface's opening(s) of one record (the surface cleared once at least);
    // `readback`: the harness reads the targets after this record (their nearest resolves are made after the last run).
    void recordPasses(QRhi *rhi, QRhiCommandBuffer *cb, ColorTarget &target, QRhiResourceUpdateBatch *updates,
                      bool draw, bool readback);
    bool build(QRhi *rhi, ColorTarget &target, bool withPasses, QString *error);
    // N3.2: a pass with its own vertex stage: its pipelines (two when its front face is chosen per record).
    // N3.4: `sorted`, the pass's sorted pack and its outputs on the owner (a transparency target not admitted).
    bool buildGeometryPass(QRhi *rhi, Resources &r, int index, QRhiRenderPassDescriptor *renderPass, int samples,
                           QString *reason, int *objects, bool sorted = false);
    // N3.2: a batched pass's batches the arena holds (its batch table's pairs, at most kMaxBatches).
    int batchCapacity(const ModePass &pass) const;
    // N3.2: the meshes' and streams' state, noted on the source only when their objects changed (never per record).
    void noteMeshBuffers();
    // N3.2: one pass's draw on its open render pass (pipeline, viewport, the arena's offsets, inputs, the draw call).
    // `triangleVertices`: the core's geometry's count at `triangle` (3: a triangle; ABI 32: 6, the card's own quad).
    void drawPass(QRhi *rhi, QRhiCommandBuffer *cb, int index, const QRect &viewport,
                  const QRhiCommandBuffer::VertexInput &triangle, const QRect &scissor, quint32 triangleVertices = 3);
    // N3.2: a count or a selector for this record (a number, the mesh's, a record u32 field, a setting).
    quint32 resolveCount(const DrawCount &count, quint32 meshCount) const;
    // N3.2 audit 4 (H2, M1): pass `index`'s draw refused this record: `what` (a DrawRefusal) asked `asked` of a buffer
    // holding `held`. The reason is made, and noted in the mesh-buffer state, once at the refusal's edge; the record's
    // reason names it.
    void refuseDraw(int index, int what, quint64 asked, quint64 held);
    // ABI 60 (8.W, its audit): draws this content left undone (refused, or a source gone). A persistent target's run
    // that missed one holds nothing, so its next record draws it whole again.
    quint64 m_drawsMissed = 0;
    // N3.2: the passes' blocks into the arena's CPU copy (a batched pass: one copy a batch, its u_srpss_batch set).
    void fillArena();
    // N3.2: the drawn passes' meshes all uploaded.
    bool meshesReady() const;
    // Which passes' meshes are missing (bit `pass` when its mesh or its instance source is; none set: none), read in
    // place.
    PassMask missingMeshMask() const;
    // N3.3 (D16): the storage at this record (made, kept or made again; its edge kernels recorded now, before any pass);
    // false with the reason (the content's failure, latched like a build's).
    bool syncStorage(QRhi *rhi, QRhiCommandBuffer *cb, const ColorTarget &target, QString *error);
    // ABI 42 (D3): each geometry buffer's key read from the record and made resident (ModeStorage::syncGeometry), the
    // arena opened when the source names a new one; m_geometryWaiting when a geometry buffer has no key resident yet.
    bool syncGeometry(QRhi *rhi, QRhiCommandBuffer *cb, const ModeProgram &program, QString *error);
    // N3.3: which compute entries dispatch at this drawn record (their trigger has new work), u_srpss_compute filled into
    // the arena's copy for each.
    void decideDispatches();
    // N3.3: one compute entry's dispatch (its own QRhi compute pass; under the single-pass control the pass stays open
    // for the next entry). `open`: a compute pass is open; `pending`: the record's uploads, for the first pass.
    void recordCompute(QRhi *rhi, QRhiCommandBuffer *cb, int index, QRhiResourceUpdateBatch **pending, bool *open);
    // N3.3: a compute entry's group count on one axis for this record (0: nothing to dispatch).
    quint32 computeGroups(QRhi *rhi, const ModePass &pass, int axis) const;
    // N3.3: a storage buffer's record count for a draw reading it (its bytes over `stride`).
    const ModeStorage::Buffer *storageBuffer(const QByteArray &name) const { return m_storage.buffer(name); }
    // N3.3: a compute entry's bindings (its block, its resources by access, its samplers), in build()'s order.
    bool computeBindings(const Resources &r, int index, QList<QRhiShaderResourceBinding> *out) const;
    void pack(QRhi *rhi, const ColorTarget &target);
    // The QRhi objects of the passes only: a rebuild (a new program, a failed build) keeps the record of the frame in the
    // target, so a failure leaves that frame for the route to fade the card out over (round 2, M4).
    void releasePipelines();
    LatchKey latchKey(QRhi *rhi, const ColorTarget &target) const;
    // The textures: a removed one released, a lost one named and its owner told (keepsTarget, before anything is
    // recorded).
    void retireTextures();
    // Record: each drawn texture with a new image gets its candidate (a job submitted, or the pixels kept), then the
    // item's textures commit together when every candidate is ready (uploads recorded into `updates`, outputs imported).
    // Returns the kind of image change this record made ("" when none) and the bytes it moved.
    QString advanceTextures(QRhi *rhi, QRhiResourceUpdateBatch *updates, qint64 *bytes);
    bool uploadInFrame(QRhi *rhi, QRhiResourceUpdateBatch *updates, GpuTexture &gpu,
                       const QSharedPointer<TextureImage> &image, quint64 generation);
    // ABI 43 (N5.2g): every output of `first`'s recipe gets its candidate: one job for them all (a job service, not
    // in-frame, and the input's pixels when the recipe samples one), or the in-frame form at the commit. True when a
    // job was submitted.
    bool startField(const std::shared_ptr<JobService> &service, const ModeTexture &first, qint64 *bytes);
    // ABI 43: at the commit's record, after advanceTextures: each recipe whose outputs commit in the frame recorded by
    // the shared recorder over its input's front (`*updates`, the record's uploads, taken by its first pass: then null),
    // its outputs made the fronts; a recipe that cannot be recorded names its outputs lost with the reason.
    void recordFieldsInFrame(QRhi *rhi, QRhiCommandBuffer *cb, QRhiResourceUpdateBatch **updates);
    // ABI 43: a job whose field outputs are past their deadline (its candidates in flight) gives way to the in-frame form.
    void fieldDeadlines();
    // A published job output imported into Qt's QRhi (null on failure, recorded), then made the front (audit N38 L5:
    // the item's commit imports every output before any front switches).
    RhiOwned<QRhiTexture> importTexture(QRhi *rhi, GpuTexture &gpu, const UploadJob &job);
    void adoptImport(GpuTexture &gpu, RhiOwned<QRhiTexture> imported, const UploadJob &job);
    // Every texture the drawn program samples has a front.
    bool texturesReady() const;
    // ABI 35: the chains of the fronts committed with mips (their uploads submitted first: `pending` is handed to the
    // command buffer when a chain is made), one compute pass a level, before any pass of the record. A chain that cannot
    // be made is the texture's failure (its front released, the owner told).
    void recordTextureChains(QRhi *rhi, QRhiCommandBuffer *cb, QRhiResourceUpdateBatch **pending);
    // N5.7a: what a still draws, as bytes (its program, target, triangle, blocks and the fronts its passes sample).
    QByteArray stillSignature(const ColorTarget &target, const float *triangle) const;
    // ABI 27: a bloom step's first downsample's triangle: the target's own (`own`) with its uv moved by the item's place
    // in its surface-sized source (ABI 28: `sceneCard`'s, sceneAnchor: the item at the content's origin, no move;
    // sceneItemRect: columns from the left, rows under the item, over the source's
    // allocation), so level 0 pairs the pixels Python's SceneTarget pairs from the item's own pixel; `own` itself for a
    // source of explicit size, no card, or the bloom_at_target_origin control.
    void bloomTriangle(const BloomSpec &spec, const ModeCard &sceneCard, const float *own, float *out) const;
    GpuTexture *slot(const QByteArray &name);
    GpuTexture *front(const QByteArray &name);
    const GpuTexture *front(const QByteArray &name) const;
    GpuTexture *freeSlot();
    // The front goes: an imported one to the window's retire list (Qt's frames may still sample it), Qt's own at once
    // (QRhi defers its native release).
    void releaseFront(GpuTexture &texture);
    // The candidate goes: its job cancelled (an output it published first is released at once: never sampled).
    void dropCandidate(GpuTexture &texture);
    void clearSlotIfEmpty(GpuTexture &texture);
    const std::shared_ptr<JobService> &jobService(QRhi *rhi);
    void reportTextures();

    std::shared_ptr<ModeSource> m_source;
    std::shared_ptr<WindowSurfaces> m_registry;
    std::unique_ptr<Resources> m_res;
    ContentLatch m_latch;
    QByteArray m_toldLabel;                  // ABI 92: the label the pipelines held were last told under
    GpuTexture m_textures[kMaxModeTextures];
    MipChainKernel m_textureChains;          // ABI 35: the item textures' box kernel (mip_chain.h)
    FieldRecorder m_fieldRecorder;           // ABI 43: the in-frame form of the item's field recipes (field_recipe.h)
    QStringList m_committed;                 // ABI 43: the textures this record committed (the ready edge's names)
    QHash<QByteArray, quint64> m_fieldFailed; // ABI 43: a field output's generation the frame could not make
    CubePrefilter m_cubePrefilter;           // ABI 42: a cube target's levels (cube_prefilter.h)
    // ABI 70 (the whole-scene upscale, P2.1): its DLSS step, the jitter's phase (a drawn frame each), the prev_ members'
    // values (frameSerial's: the previous accepted frame's and this one's), and the sizes the step evaluates at.
    SceneUpscale m_upscale;
    quint64 m_jitterFrame = 0;
    QPointF m_jitterPixels;
    QPointF m_jitterShift;                   // ABI 89: the same without the method's signs: how far the scene moved
    quint64 m_prevSerial = 0;
    bool m_prevSeen = false;
    QHash<QByteArray, QByteArray> m_prevValues;
    QHash<QByteArray, QByteArray> m_lastValues;
    QSize m_upscaleRender;
    QSize m_upscaleCard;
    // A texture or storage object made, made again or released, whoever owns it (this content, its targets, stages or
    // storage): the bindings are rebuilt, and a mesh pass's own views and descriptors with them.
    quint64 m_textureObjects = 0;
    QStringList m_textureFailures;           // "<name> could not be created ...", until a new image of that name
    QStringList m_texturesLost;
    QStringList m_lostNames;                 // the names last reported lost (the edge fires for a new one)
    TextureReport m_report;
    const QRhi *m_serviceRhi = nullptr;      // the QRhi the job service was looked up for
    std::shared_ptr<JobService> m_service;
    // One block per pass, kept and overwritten per frame (audit L4); rebuilt from the settings when they change.
    QList<BlockValues> m_blocks;
    quint64 m_blocksGeneration = 0;
    // The frame's plan and the program and schema it was made for (the schema held, so its address names it), with the
    // passes as the state reports them, which change with the program alone.
    FramePlan m_plan;
    quint64 m_planProgram = 0;               // 0: none made
    const frame_abi::Schema *m_planSchema = nullptr;
    QSharedPointer<const RuntimeSchema> m_planLayout;
    QJsonObject m_passFacts;
    bool m_draw = false;
    bool m_refused = false;
    QString m_reason;
    QJsonObject m_facts;
    const QRhiTexture *m_drawnTexture = nullptr;
    QSize m_drawnSize;
    qint64 m_drawnFrameBind = 0;             // the bind whose frame the target holds (frameBind at the drawn record)
    QByteArray m_stillSignature;             // N5.7a: what the still last drew (empty: nothing of a still's)
    bool m_keptTarget = false;               // the last record kept the target (a still's unchanged frame)
    WarmUnits m_warmUnits;                   // ABI 53: the current build's pipeline creates (render thread)
    qsizetype m_warmNext = 0;                // the next one to run
    quint64 m_recordedSerial = 0;            // ABI 53 (H1): the source's frameSerial at the previous record
    quint64 m_warmPostReleases = 0;          // the stages' pipelineReleases when they were queued
    WarmCounts m_warm;                       // ABI 53: the current build's reading and the lifetime totals (M2)
    std::shared_ptr<PrimeBatch> m_prime;     // ABI 59: the current build's primes (null: none)
    std::shared_ptr<JobService> m_primeService;
    qsizetype m_primeWaitUnit = -1;          // the unit the warm step waits on, since m_primeWaitSinceNs
    qint64 m_primeWaitSinceNs = 0;
    bool m_cardQuad = false;                 // ABI 32: this record's vertices hold the card's own quad (cardQuad)
    SceneTargets m_targets;                  // N3.1 (D14 choice B: the content owns its targets)
    ModeMeshes m_meshes;                     // N3.2 (D15 choice A: the content owns its meshes)
    ModeStreams m_streams;                   // N3.2: the streams and the block arena
    QByteArray m_arena;                      // N3.2: the arena's CPU copy, written whole per drawn record (choice D)
    QStringList m_meshesLost;                // N3.2: drawn meshes with nothing to upload from (a content made again)
    QStringList m_meshesLostNoted;           // N5.2c: the names last told to the owner (the edge fires for a new one)
    // N3.2 audit 4's side defect: the waiting reason (textures uploading or lost, meshes lost), made at its edge only,
    // and what it was made for.
    bool m_waitingValid = false;
    quint64 m_waitingProgram = 0;
    int m_waitingJobs = 0;
    PassMask m_waitingMeshes;
    QStringList m_waitingLost;
    bool m_waitingGeometry = false;          // ABI 42
    QString m_waitingReason;
    QByteArray m_batchShadow;                // N3.2: the batched passes' indirect commands (form 3), written per record
    quint64 m_meshBuffersNoted = ~quint64(0); // N3.2: the meshes' and streams' objects the state was last noted for
    quint64 m_targetObjectsSeen = 0;         // the targets' object generation the bindings were made over
    quint64 m_targetReadsDone = 0;           // N3.1, harness: readback requests served
    QList<QSize> m_passTargets;              // N3.1: each pass's target content size (packed with the frame)
    // N3.3 (D16): the storage (choice B: the content's), its trigger bookkeeping per compute entry and the harness's
    // readbacks served.
    struct ComputeTrack
    {
        bool dispatched = false;             // since the content was made (a new program keeps it by the entry's name)
        bool changed = false;                // a new program changed the entry (pack, bindings, trigger): due once
        quint64 lastTrigger = 0;
        quint64 freshSeen = 0;               // audit 5 M2: its bindings' largest storage serial at its last dispatch
        quint64 texturesSeen = 0;            // ABI 64: triggerTextureKey at its last dispatch (a field entry)
        quint64 dispatches = 0;
        // What the entry was, to find it in the next program (set at a program edge only, never per record).
        QByteArray name;
        QShader shader;
        QList<ComputeBinding> bindings;
        ComputeTrigger trigger;
    };
    // Audit 5 M2: the largest serial ModeStorage made the entry's storage bindings zeroed at (0: none).
    quint64 entryFreshKey(const ModePass &pass) const;
    // ABI 64 (R-302): the images the field's entries sample, as one number (the fronts drawn now; 0: they sample none).
    // The entries of one field are one piece of work (a later one reads what an earlier one wrote), so all rerun.
    quint64 triggerTextureKey(const QByteArray &field) const;
    // ABI 46 (N5.6, D3): every geometry buffer `pass` binds holds the record's key (decideDispatches holds it if not).
    bool geometryKeysResident(const ModePass &pass) const;
    // Audit 5 M2: the tracks of a new program, each entry's kept from the last program by its name.
    void retrackCompute(const ModeProgram &program);
    ModeStorage m_storage;
    GeometryArena m_geometryArena;           // ABI 42 (D3): the content's own view of the activation's arena
    quint64 m_geometryArenaSerial = 0;       // the source's name this view was opened for
    QHash<QByteArray, GeometryKey> m_geometryKeys; // the record's keys, assigned in place (no allocation per record)
    bool m_geometryWaiting = false;          // a geometry buffer has no resident key: the frame is kept
    // ABI 42 (N5.6): the check entry's readback in flight (taken at a later record, reported once), and whether a
    // results buffer past kMaxCheckReadbackBytes was noted.
    std::shared_ptr<CheckReadback> m_check;
    bool m_checkRefusedNoted = false;
    void reportCheck();
    // ABI 42 (N5.6): the entry's "when" field is 0 at this record (`entrySkipped` counts it: mode_entries_skipped).
    bool whenOff(int index) const;
    bool entrySkipped(int index) const;
    // Whether drawPass would record no draw for this pass at this record (its "when", no resolve, no instance, vertex,
    // batch or command). A draw that would be refused or missed is not "nothing": drawPass says why.
    bool drawsNothing(int index) const;
    // ABI 82: the colour attachments of `target`, a bit each, whose resolve a run ending at pass `last` has to make: those
    // read before the target's next run of this record, or all when no later run is drawn (or the target is cleared or
    // kept by rules of its own). The samples are stored either way, and the next run resolves what is read after it.
    quint32 resolvesRead(int target, int last) const;
    bool defocusRuns(int index) const; // whether recordDefocus draws the step at this record (so runs on its onto target)
    // Harness (skip_scene_passes): the program's passes named by the control, at the control's and the program's
    // generations; one load a record at rest.
    void syncSkippedPasses();
    // ABI 86 (N6.7): a geometry pass's mesh form (mesh_shader_pass.h): made at the build, drawn in the pass's place;
    // drawMeshForm false: this pass has none.
    bool buildMeshForm(QRhi *rhi, Resources &r, int index, QRhiRenderPassDescriptor *renderPass, int samples,
                       const QList<QRhiGraphicsPipeline::TargetBlend> &blends, QString *reason);
    bool drawMeshForm(QRhi *rhi, QRhiCommandBuffer *cb, int index, const QRect &viewport, const QRect &scissor);
    PassMask m_skippedPasses;
    quint64 m_skippedGeneration = 0;
    quint64 m_skippedProgram = 0;
    // ABI 60 (8.W): a persistent target's key at this record (false: a still, or no such field: drawn every record).
    bool persistentKey(const TargetDeclaration &decl, quint32 *key) const;
    ComputeTrack m_compute[kMaxModePasses];
    bool m_dispatch[kMaxModePasses] = {};
    quint64 m_computeProgram = 0;            // the program the tracks are of
    quint64 m_freshGeneration = 0;           // the storage made again (fresh) this many times
    quint64 m_storageObjectsSeen = 0;        // the storage's objects the bindings were made over
    quint64 m_storageNoted = ~quint64(0);    // the storage's objects the state was last noted for
    bool m_storageHeldHere = false;          // this content made storage (a later one of the source finds it lost)
    quint64 m_storageReadsDone = 0;          // harness readbacks served
    quint64 m_storageCapturesDone = 0;       // N3.9: display move captures served
    // N3.9: the compute entries whose every storage buffer a carried history seeded keep it (not fresh).
    void markSeeded(const ModeProgram &program, const QList<QByteArray> &seeded);
    // N3.4 (D17): the stages' objects (the content's), the program's bloom and defocus steps (derived once per program),
    // the device gate's answer (decided per QRhi, program and harness control: never per record) and the stages' object
    // generation the bindings were made over.
    PostStages m_post;
    QList<BloomSpec> m_bloomSpecs;
    QList<DefocusSpec> m_defocusSpecs;
    QList<EnvironmentSpec> m_environmentSpecs;   // N5.2c (derived once per program)
    QList<QRhiTexture *> m_environmentPhotos;    // each one's photo front, written in place per record
    quint64 m_specsProgram = 0;
    bool m_stagesDeclared = false;            // the drawn program holds a stage step (its records' time is counted)
    const QRhi *m_gateRhi = nullptr;
    quint64 m_gateProgram = 0;
    quint64 m_gateControls = 0;
    quint64 m_gateSampleControls = 0;
    quint32 m_dormant = 0;                   // the transparency targets not admitted on this device (bit: target)
    quint64 m_postObjectsSeen = 0;
    // The target a pass draws into this record: its own, or a dormant transparency target's owner (the sorted fallback).
    int effectiveTarget(int pass) const;
    // N3.4: the gate (D17 point 3) at its edge, the stages' objects at the targets' sizes; false with the reason.
    void decideTransparencyGate(QRhi *rhi);
    bool syncStages(QRhi *rhi, QString *error);
    // N3.4: the read level of a defocus step (its block's u_defocus_level as packed) and its radius.
    int defocusLevel(int pass) const;
    float defocusRadius(int pass) const;
    // N3.4: a defocus step's record: the layer's mips and the clip, then a run on the onto target with the gather and the
    // sprites (cleared there first when no pass drew it yet this record).
    void recordDefocus(QRhi *rhi, QRhiCommandBuffer *cb, int index, QRhiResourceUpdateBatch **pending, bool *cleared,
                       bool readback);
    // N3.4: each defocus step's block offsets of its level and radius (derived with the specs, never per record).
    int m_defocusLevelOffset[kMaxModePasses] = {};
    int m_defocusRadiusOffset[kMaxModePasses] = {};
};

} // namespace srpss_core
