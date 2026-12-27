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
// One rule fills the block, by member name, from exactly one of three sources:
// 1. the core's conventions (kModeCoreMembers, one table for every mode: what the Python renderers compute per frame
//    from the card and the target: the item's sizes and quarter turns, the dpr, the fade, the border width, the maps
//    from the target's pixel to the window's and to the item, the target's pixels);
// 2. the mode's settings (SettingValues: checked when they are given; under names and shapes the core holds, a change is
//    its numbers alone, each put at a place found once: SettingPlaces);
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
#include "mesh_buffers.h"
#include "mesh_shader_pass.h"
#include "mode_schema.h"
#include "post_stages.h"
#include "program_blocks.h"
#include "scene_targets.h"
#include "scene_upscale.h"

#include <QtCore/QByteArray>
#include <QtCore/QHash>
#include <QtCore/QJsonObject>
#include <QtCore/QList>
#include <QtCore/QPointF>
#include <QtCore/QSize>
#include <QtCore/QString>
#include <rhi/qrhi.h>
#include <rhi/qshader.h>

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
    // N3.2 (D15): its own vertex stage and geometry (mode_program.h's header, mesh_buffers.h).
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
    // ABI 86 (N6.7, mesh_shader_pass.h): "mesh_shader": {"groups": [x, y, z], "task": bool}: a mesh stage (and a task
    // stage) as SPIR-V after the pass's packs, drawing `groups` workgroups (numbers or names, as a compute entry's).
    // With a vertex stage of the pass's own it draws in that stage's place where the device has mesh shaders. ABI 95:
    // without one it stands alone: its program is refused where the device has none. Its stages read what the packs
    // declare.
    QByteArray meshStage;
    QByteArray taskStage;
    MeshStageInfo meshInfo;
    MeshStageInfo taskInfo;
    // ABI 95: "depth_first": true: the pass's depth is drawn alone, then its colour where that depth stood, so nothing
    // it hides is shaded; "per_triangle": the fragment's inputs that hold one value for each triangle
    // (perprimitiveEXT).
    bool depthFirst = false;
    QList<QByteArray> perTriangle;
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
    int upscaleModel = kDlssModelDefault;    // ABI 97: "model", DLSS's by its letter ('a' is 1)
    // ABI 79 (P4): "upscale": "dlss" or "fsr"; FSR's "camera": "<pass>.<member>", an earlier pass's mat4 projection
    // (GL-style or Vulkan-corrected) the camera's near, far and vertical field are read from each frame.
    UpscaleMethod upscaleMethod = UpscaleMethod::Dlss;
    int upscaleCameraPass = -1;
    QByteArray upscaleCameraMember;

    bool ownVertex() const { return vertex.isValid(); }
    bool batched() const { return !batches.isEmpty(); }
    bool meshShader() const { return !meshStage.isEmpty(); } // ABI 86
    bool ownGeometry() const { return ownVertex() || meshShader(); } // ABI 95: not the core's triangle
    // A bloom, defocus or (N5.2c) environment step: recorded outside the runs of passes, with render passes of its own.
    bool stepOfItsOwn() const
    {
        return depthClear                     // ABI 49: no render pass of its own; it marks the next run's begin
            || stage == StageKind::Bloom || stage == StageKind::Defocus || stage == StageKind::Environment
            || prefilter                      // ABI 42
            || upscale;                       // ABI 70
    }
};

// ABI 99: the shaders of the program an item is about to be given, unpacked off the GUI thread: at the start its first
// program held that thread some 30 ms for them, in the middle of the start's own transition. An item takes what it finds
// here and unpacks the rest itself, so a set that is missing, unfinished or another program's costs only the work done
// as before. One set for the process, held until as many programs took from it as asked for it (a display each) or
// another set replaces it. Any thread.
class ShadersAhead
{
public:
    static int unpack(const QList<QByteArray> &packs); // how many it unpacked; ends early once its set is gone
    static QShader find(const QByteArray &pack);       // invalid: not here
    static void taken();                               // one program took what it found
    static qsizetype size();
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
    void beginProgram() { ++m_program; m_tookAhead = false; }
    void endProgram();
    QShader shader(const QByteArray &pack);
    qsizetype size() const { return m_shaders.size(); }
    quint64 unpacked() const { return m_unpacked; } // the packs it has decompressed itself, in all

private:
    struct Entry
    {
        QShader shader;
        quint64 used = 0;
    };
    QHash<QByteArray, Entry> m_shaders;
    quint64 m_program = 0;
    quint64 m_unpacked = 0;
    bool m_tookAhead = false;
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

// A mode's settings as the core holds them: their names (in order, each once), what each was given as, and every number
// in that order. A transition's frame changes the numbers alone (ABI 94).
struct SettingValues
{
    static constexpr int kPlain = -1; // given as one number itself; any other: the length of the list it was given as
    QList<QByteArray> names;
    QList<int> given;
    QList<double> numbers;

    // From the JSON object Python writes (name -> number or list of numbers); false with `error` for any other value.
    static bool fromJson(const QJsonObject &settings, SettingValues *out, QString *error);
    QJsonObject toJson() const;
    int count(int name) const { return given.at(name) == kPlain ? 1 : given.at(name); }
    bool sameShape(const SettingValues &other) const { return given == other.given && names == other.names; }
    // Whether these are the numbers held, bit for bit (a negative zero is another number); as many as `numbers`.
    bool holds(const double *other) const;
};

// Where the numbers of a program's settings go: the names looked up once, for one program and one list of names and
// shapes (ModeProgram::settingPlaces).
struct SettingPlaces
{
    // Numbers [first, first + count) into the pass's member. `overridden`: the pass has a setting of its own for that
    // member ("<member>@<pass>"), which stands; these are checked as if they were put, and not put.
    struct Member { int first; int count; int pass; int member; bool overridden; bool build; };
    struct Drawn { int number; QByteArray name; bool build; };                 // a draw's count, a buffer's size
    QList<Member> members;
    QList<Drawn> drawn;
};

// The settings packed: each pass's block (an empty one for a pass without) and the numbers the draws name.
struct PackedSettings
{
    SettingPlaces places;
    QList<BlockValues> blocks;
    QHash<QByteArray, double> drawn;

    // The numbers that differ from `before` (null: every one) to their places; false with the reason for one with no
    // defined conversion or a list of the wrong length: what was put before it then stands, so a caller puts them
    // into a copy. `build` (may be null) is set when a build reads one of them (a storage buffer's size, a defocus
    // step's level): only then may what failed to build with the old numbers come right with these.
    bool put(const double *numbers, const double *before, bool *build, QString *error);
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
    bool needsCard() const;
    // The item's textures the passes sample (each once, in first-use order).
    QList<QByteArray> sampledTextures() const;
    // Why a texture of these mips cannot be sampled by this program (empty: it can): a sampler that reads mips of a
    // texture set without them.
    QString textureFits(const QByteArray &texture, bool mips) const;

    // The one rule (the header) for what is known: `schema` and `settings` may be null (not given yet). False with the
    // reason (unknown, unfilled, a field that does not fit, a name with two owners). `ready`: everything a draw needs
    // is known (settings may be absent when the core and the record fill every member).
    // Of the settings it reads the names alone: what it admits holds for every number under the same names and shapes.
    bool check(const frame_abi::Schema *schema, const SettingValues *settings, bool *ready, QString *error) const;
    SettingPlaces settingPlaces(const SettingValues &settings) const;
    // The settings packed into new blocks, with their places; refused on a value of the wrong size or with no defined
    // conversion.
    bool packSettings(const SettingValues &settings, PackedSettings *out, QString *error) const;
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

// What the content's half of the program's rules reads as well (mode_content.cpp): a name's form, a pass's compare and
// blend states as QRhi's.
bool passName(const QByteArray &name);
bool targetTextureName(const QByteArray &name);
QRhiGraphicsPipeline::CompareOp rhiCompare(DepthTest test);
void applyCompare(QRhiSampler *sampler, SamplerCompare compare);
QRhiGraphicsPipeline::TargetBlend outputBlend(const PassOutput &output);
bool sameOutput(const PassOutput &a, const PassOutput &b);

} // namespace srpss_core
