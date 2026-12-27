// Meshes and buffers (Current_Plan.md item 8b, N3.2; decision D15 in Docs/Future_Work/Native_Core_P3_Decisions.md): the
// data a pass with its own vertex stage draws, and the one buffer every block of a content lives in.
//
// - Meshes (D15 point 2, choice A): data from Python, as a texture is. A mesh is a name, interleaved f32 vertex bytes with
//   their attributes (name, components, offset) and stride, and optionally a per-instance stream of the same shape. The
//   GUI thread stores the bytes (a new generation); the render thread uploads them once, at the next record, into an
//   Immutable QRhiBuffer and drops the core's copy. A replaced mesh is uploaded in the record that first draws it and its
//   old buffer goes after that record (QRhi defers the native release past the frames in flight). Content scope:
//   released with the content. A content made again has no copy to upload from: the mesh is reported lost and the passes
//   that draw it wait until the owner sends it again. The built-in mesh `quad` is the item quad's four vertices exactly
//   as the Python host's VAO holds them (rendering/quick/visualizer/render_host.py _ensure_quad), attribute `aPosition`.
// - Streams (D15 point 4, choice B, E): a record's f32 (or u32 array) field bound by name as an instance stream (a
//   Dynamic VertexBuffer read as per-instance attributes, written by the fast path), a storage stream (a Static
//   StorageBuffer, uploadStaticBuffer of the used bytes through a QByteArray the stream keeps across records), or an
//   indirect stream (a Dynamic IndirectBuffer of 16-byte commands {vertexCount, instanceCount, firstVertex, 0}). Each is
//   sized at the build from its field's capacity and never resized; written only by a record that draws. The streams
//   hold the schema they were built from (audit 4 H1: their fields point into it) and are built again when the bound
//   schema's fingerprint changes.
//   An instance stream is drawn exactly its used records (audit 4 H2): its pass's instance count is the stream's used
//   records this record ("mesh", the default), and any other count refuses that pass's draw with the reason. QRhi's
//   fast path is a whole-buffer update, so the bytes past the used length are another frame slot's on Vulkan and
//   undefined on OpenGL. Only a storage stream (one buffer, uploadStaticBuffer of the used bytes) keeps the bytes past
//   its used length from an earlier record.
// - The block arena (D15 point 3, choices C and D): every block of a content in one Dynamic UniformBuffer at offsets
//   rounded up with QRhi::ubufAligned, given per draw as dynamic offsets; written whole once per record from the content's
//   CPU copy through beginFullDynamicBufferUpdateForCurrentFrame, never a batch update.
// - Counts and selectors (D15 point 1): a number, or a name the record (a u32 scalar field) or the settings fill.
//
// Render thread only, but the declarations (any thread) and the process-wide counts (any thread).
#pragma once

#include "rhi_owned.h"

#include <QtCore/QAtomicInteger>
#include <QtCore/QByteArray>
#include <QtCore/QHash>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonObject>
#include <QtCore/QJsonValue>
#include <QtCore/QList>
#include <QtCore/QSharedPointer>
#include <QtCore/QString>
#include <QtCore/QStringList>
#include <rhi/qrhi.h>

#include <memory>

namespace srpss_core {

namespace frame_abi {
struct Field;
struct Schema;
}
class RuntimeSchema;

constexpr int kMaxModeMeshes = 8;
constexpr int kMaxModeStreams = 16; // Extruded Bubble with all its parts on has nine; what a pass reads is held below
constexpr int kMaxPassStorage = 4;
// ABI 37 (N5.2d): a layout holds up to 16 attributes (8 before): Glass Shatter's shards carry 16 per vertex and
// Crumble's chunks 11 (rendering/quick/transitions/run_geometry.py). A pass still reads at most kMaxPassInputs vertex
// inputs in all (its mesh's and its instance source's): 16, OpenGL's guaranteed GL_MAX_VERTEX_ATTRIBS and Vulkan's
// guaranteed maxVertexInputAttributes, the cap it had before (2 x 8).
constexpr int kMaxMeshAttributes = 16;
constexpr int kMaxPassInputs = 16;
constexpr qint64 kMaxMeshBytes = qint64(64) << 20;
constexpr int kMaxBatches = 64;
// D15 point 3: a pass's bindings carry at most this many dynamic-offset blocks (inside OpenGL's 8 a bind and Vulkan's
// specification minimum of 8 a set). Refused past it by the program's check, as a batch table past kMaxBatches pairs is
// (audit 4 L4).
constexpr int kMaxDynamicOffsetBlocks = 4;
constexpr quint32 kIndirectCommandBytes = 16; // {vertexCount, instanceCount, firstVertex, firstInstance}
extern const char kBuiltinQuadMesh[];         // "quad"
extern const char kBatchMember[];             // "u_srpss_batch": the core's per-batch member (D15 point 6)

// ------------------------------------------------------------------------------------------- declarations (any thread)

struct MeshAttribute
{
    QByteArray name;
    int components = 0; // 1 to 4 floats
    quint32 offset = 0; // bytes, in the record of `stride`
};

// The interleaved f32 records of a mesh's vertices, its instance stream, or an instance stream: a stride and its
// attributes, each inside the record.
struct RecordLayout
{
    quint32 stride = 0;
    QList<MeshAttribute> attributes;

    bool valid() const { return stride > 0 && !attributes.isEmpty(); }
    const MeshAttribute *attribute(const QByteArray &name) const;
    QJsonObject toJson() const;
};
// {"stride": bytes, "attributes": [{"name", "components", "offset"}, ...]}; false with the reason.
bool parseRecordLayout(const QJsonValue &value, RecordLayout *out, const QString &label, QString *error);

// A count or a selector (D15 point 1): a number, or the name of a record u32 scalar or a setting; `mesh` for a vertex count
// that is the mesh's.
struct DrawCount
{
    enum class Kind { Number = 0, Named = 1, Mesh = 2 };
    Kind kind = Kind::Number;
    quint32 number = 0;
    QByteArray name;

    QJsonValue toJson() const;
};
bool parseDrawCount(const QJsonValue &value, bool meshAllowed, DrawCount *out);

enum class StreamKind { Instance = 0, Storage = 1, Indirect = 2 };
QString streamKindName(StreamKind kind);

struct StreamDeclaration
{
    QByteArray name;
    QByteArray field;          // the record's array field (f32, or u32 for storage and indirect)
    StreamKind kind = StreamKind::Storage;
    RecordLayout layout;       // an instance stream's records
    // D15 point 4 (the lead, 15 Nov): an f32 stream's used length, a record u32 scalar counting the field's f32
    // elements, with an at_most rule no larger than the field's count; only those bytes are written each record (a
    // variable-length consumer never pays the capacity). Required for an f32 field, refused for a u32 one.
    QByteArray used;
    quint32 capacity = 0;      // derived at the check: the field's bytes

    QJsonObject toJson() const;
};
// {"name", "field", "kind": "instance" | "storage" | "indirect", "layout"?: {...} (instance only), "used"?: a u32
// field (an f32 field's used elements)}.
bool parseStreamDeclaration(const QJsonValue &value, StreamDeclaration *out, QString *error);
// Why the record's `field` cannot feed `stream` (empty: it can): an array of f32 or u32 (indirect: u32 in fours), a
// whole number of an instance stream's records.
QString streamFieldFits(const StreamDeclaration &stream, const frame_abi::Field &field);
// Why `stream`'s used length does not fit (empty: it does): an f32 field names a u32 scalar `used` whose at_most rule
// bounds it within the field's count; a u32 field names none. `used` is null when the schema has no such field.
QString streamUsedFits(const StreamDeclaration &stream, const frame_abi::Field &field, const frame_abi::Field *used);

// A full blend declaration (D15 point 1): {"color": [op, src, dst], "alpha": [op, src, dst]}.
bool parseBlendObject(const QJsonValue &value, QRhiGraphicsPipeline::TargetBlend *out);
QJsonObject blendJson(const QRhiGraphicsPipeline::TargetBlend &blend);

// D15 point 3 (GPU-free; rendering/native/streams.py mirrors it): each block's offset at `alignment` (a power of two, or
// 1), and the arena's size.
struct ArenaLayout
{
    QList<quint32> offsets;
    quint32 size = 0;
};
ArenaLayout arenaLayout(const QList<quint32> &sizes, int alignment);

// ------------------------------------------------------------------------------------------- the GUI thread's meshes

// A mesh's bytes as the core holds them until the render thread uploads them. Counted while alive.
struct MeshImage
{
    const QByteArray vertices;
    const QByteArray instances;
    const QByteArray indices;         // ABI 82: a welded mesh's (u32), its `vertices` each once

    MeshImage(const QByteArray &vertices, const QByteArray &instances, const QByteArray &indices = QByteArray());
    ~MeshImage();
    MeshImage(const MeshImage &) = delete;
    MeshImage &operator=(const MeshImage &) = delete;
};

struct ModeMesh
{
    QByteArray name;
    quint64 generation = 0;           // process-wide, never reused
    RecordLayout vertexLayout;
    RecordLayout instanceLayout;      // invalid: no instance stream
    quint32 vertexCount = 0;
    quint32 instanceCount = 0;
    bool storage = false;             // N3.3 (D16 point 2): also a StorageBuffer a compute entry reads (D3's geometry)
    quint32 ownVertices = 0;          // ABI 82: the ones a welded mesh keeps (0: not welded)
    QSharedPointer<MeshImage> image;  // the core's copy, until the render thread takes it

    QJsonObject toJson() const;
};
// ABI 82 (the waste audit's finding 5): `vertices` (records of `stride` bytes) with a repeated record kept once where it
// comes again soon (in the same triangles or the next rows of a grid; one that comes again much later may be kept twice),
// in the order first met, and each vertex's place among them (u32). Drawn by those places the same vertices come in the
// same order, so the picture is the same, but the card works on a shared corner once or twice, not once a triangle.
// Equal means equal bytes.
void weldVertices(const QByteArray &vertices, quint32 stride, QByteArray *own, QByteArray *indices);
// GUI thread: a mesh from its declaration ({"vertices": layout, "instances"?: layout, "storage"?: true, "weld"?: true})
// and bytes, only lent for the call: the image holds its own copy. Refused with the reason (a bad name, layout or byte
// count, past kMaxMeshBytes, the built-in name). ABI 82: "weld" welds it here; the
// passes go on counting its vertices as sent. Not with "storage" (a compute entry reads the vertices as sent), nor drawn
// by indirect commands, batches or a shader reading gl_VertexIndex.
bool makeModeMesh(const QByteArray &name, const QByteArray &declaration, const QByteArray &vertices,
                  const QByteArray &instances, ModeMesh *out, QString *error);

// ------------------------------------------------------------------------------------------- process-wide counts

struct MeshBufferCounts
{
    int meshes = 0;            // mesh buffers resident (vertex and instance buffers counted once per mesh)
    qint64 meshBytes = 0;
    int meshImages = 0;        // the core's copies not yet uploaded
    qint64 meshImageBytes = 0;
    qint64 meshUploads = 0;
    int streams = 0;           // stream buffers
    qint64 streamBytes = 0;    // their capacity (a Dynamic one counts once; QRhi keeps one per frame slot on Vulkan)
    qint64 streamWrites = 0;   // stream writes recorded
    qint64 streamBytesWritten = 0;
    int arenas = 0;
    qint64 arenaBytes = 0;
    qint64 arenaWrites = 0;
    qint64 buffersCreated = 0; // every QRhiBuffer this file created (the no-allocation proof: flat in a steady minute)
    qint64 indirectDraws = 0;  // drawIndirect calls recorded
    qint64 batchedIndirect = 0; // batched passes recorded as one multi-draw (D15 point 6, form 3)
    qint64 batchedLoop = 0;     // batched passes recorded as one draw a batch (form 2)
    // The stream ring's CPU axis (D15 point 7): the render thread's time in the drawn records of a stream-bound
    // content (the whole record, the batch QRhi runs at the pass's begin included) and in their stream and arena
    // writes alone, summed; the harness reads the differences over a counted run. Timed with the record's own timer
    // (N3.8's), so nothing is added at rest.
    qint64 recordsTimed = 0;
    qint64 recordNs = 0;
    qint64 streamWriteNs = 0;
    // The step before it: a frame's values packed into every pass's block (ModeContent::pack), whole and
    // ModeProgram::packFrame alone (the waste audit, 21 Dec: the record's timer starts after it).
    qint64 packNs = 0;
    qint64 packValuesNs = 0;
    qint64 drawsRefused = 0;    // audit 4: pass draws refused for a count their buffers do not hold (H2, M1)
    qint64 entriesSkipped = 0;  // ABI 42 (N5.6): entries a record skipped (its "when" field 0: no work)
    qint64 persistentKept = 0;  // ABI 60 (8.W): persistent targets' runs a record kept whole (nothing recorded)
    qint64 emptyRuns = 0;       // ABI 82: a scene target's runs not opened, every pass of them drawing nothing
    qint64 persistentRedrawn = 0; // ABI 60: their runs drawn whole for what they lost, their key unchanged
};
MeshBufferCounts meshBufferCounts();
void countDrawRefused();
void countEntrySkipped();
void countEmptyRun();
void countPersistentRun(bool kept);
void countIndirectDraw();
void countBatched(bool indirect);
void countRecordTime(qint64 recordNs, qint64 streamWriteNs);
void countPackTime(qint64 packNs, qint64 valuesNs);

// Harness controls (each the negative control of one proof; process-wide, the harness's only).
// - hide the draw-parameters features: a batched pass is recorded one draw a batch on every device;
// - a direct draw's firstInstance (0 by the rule; 3 shows QRhi's OpenGL backend ignores it);
// - every stream recreated at each record (the no-allocation proof's control);
// - the content's release skips its meshes (the retirement proof's control: counts left above zero);
// - an instance stream drawn its pass's count up to its capacity, past its used records (the used round's control,
//   audit 4 H2: the bytes past the used length alternate between frame slots on Vulkan).
void setHideDrawParameters(bool hide);
bool hideDrawParameters();
void setDirectFirstInstance(quint32 first);
quint32 directFirstInstance();
void setRecreateStreams(bool recreate);
bool recreateStreams();
void setSkipMeshRelease(bool skip);
bool skipMeshRelease();
void setInstancesPastUsed(bool past);
bool instancesPastUsed();
// - ABI 41 (N5.2f, N4.c): hide QRhi::DrawIndirect (and with it DrawIndirectMulti and the draw-parameters forms): an
//   indirect pass is refused with its reason and computeDeviceFacts reports both false, so a population's cull path
//   (drawn where the device reports no DrawIndirect) is proved on a device that has it.
void setHideDrawIndirect(bool hide);
bool hideDrawIndirect();

// ABI 41: what this device reports for QRhi::DrawIndirect and DrawIndirectMulti, less the harness control (the one
// answer the core's admission, its device facts and the draw-parameters forms all read).
bool drawIndirectAvailable(QRhi *rhi);
bool drawIndirectMultiAvailable(QRhi *rhi);

// The draw-parameters forms this device can record (D15 point 6): DrawIndirect, DrawIndirectMulti and
// ShaderDrawParameters, less the harness controls.
bool drawParametersAvailable(QRhi *rhi);

// ------------------------------------------------------------------------------------------- render thread

// A content's meshes, as uploaded (and the built-in quad).
class ModeMeshes
{
public:
    struct Gpu
    {
        QByteArray name;
        quint64 generation = 0;
        RecordLayout vertexLayout;
        RecordLayout instanceLayout;
        quint32 vertexCount = 0;
        quint32 instanceCount = 0;
        bool storage = false;         // N3.3: its vertices are also a StorageBuffer (compute reads them)
        quint32 ownVertices = 0;      // ABI 82: a welded mesh's different vertices (`vertexCount`: as sent, its indices)
        RhiOwned<QRhiBuffer> vertices;
        RhiOwned<QRhiBuffer> instances;
        RhiOwned<QRhiBuffer> indices; // ABI 82: a welded mesh's
        qint64 bytes = 0;
    };

    ModeMeshes() = default;
    ~ModeMeshes();
    ModeMeshes(const ModeMeshes &) = delete;
    ModeMeshes &operator=(const ModeMeshes &) = delete;

    // At a record: a mesh the item no longer holds goes; every mesh the item holds (`drawn`: the item's meshes, drawn by
    // a pass or not) with a new generation is uploaded into `updates` (its image taken through `take`); the built-in
    // quad is made once, when a pass draws it (`quad`), and stays until the content goes (it is outside the retire
    // loop). `lost` names the item's meshes with no image to upload from (a content made again: an undrawn one too), and
    // a mesh whose buffer could not be created (its old buffer goes with it, audit 4 L5: not drawn again until the
    // owner sends it again).
    template <typename Take>
    void sync(QRhi *rhi, QRhiResourceUpdateBatch *updates, const QList<ModeMesh> &drawn, Take take, QStringList *lost,
              bool quad);
    const Gpu *find(const QByteArray &name) const;
    bool uploadedThisRecord() const { return m_uploaded; }
    quint64 objects() const { return m_objects; } // a buffer made or gone (bindings/layout edge and still signature)
    int live() const;
    void release();
    QJsonArray stateJson() const;

private:
    bool upload(QRhi *rhi, QRhiResourceUpdateBatch *updates, Gpu &gpu, const ModeMesh &mesh,
                const QSharedPointer<MeshImage> &image, QStringList *lost);
    bool ensureQuad(QRhi *rhi, QRhiResourceUpdateBatch *updates);
    void releaseGpu(Gpu &gpu);

    Gpu m_meshes[kMaxModeMeshes + 1]; // the item's, and the built-in quad (the last)
    quint64 m_objects = 0;
    bool m_uploaded = false;
};

// A content's streams and block arena.
class ModeStreams
{
public:
    struct Stream
    {
        StreamDeclaration decl;
        const frame_abi::Field *field = nullptr; // into the schema the streams hold (m_schema: audit 4 H1)
        const frame_abi::Field *usedField = nullptr; // an f32 stream's used length (D15 point 4), the same
        RhiOwned<QRhiBuffer> buffer;
        QByteArray staging;                       // a storage stream's bytes, kept across records (D15 point 4)
        quint32 used = 0;                         // bytes written by the last record (an instance stream's draw)
    };

    ModeStreams() = default;
    ~ModeStreams();
    ModeStreams(const ModeStreams &) = delete;
    ModeStreams &operator=(const ModeStreams &) = delete;

    // At a build: one buffer per declared stream, sized from its field, and the arena of `arenaBytes` (0: none). The
    // streams hold `schema` (shared: their fields point into it) until they are released. False with the reason (the
    // content's failure).
    bool build(QRhi *rhi, const QList<StreamDeclaration> &streams, const QSharedPointer<const RuntimeSchema> &schema,
               quint32 arenaBytes, quint32 indirectBatchBytes, QString *error);
    // Whether the streams were built for a schema of `schema`'s layout (the same table, or the same fingerprint);
    // false: the content builds them again (audit 4 H1). Nothing is allocated.
    bool builtFor(const RuntimeSchema *schema) const;
    // At a record that draws: each stream's bytes from the record: an f32 stream's used elements (its used-length
    // field, at most its capacity; none written at 0), a u32 stream's whole field.
    void write(QRhi *rhi, QRhiResourceUpdateBatch *updates, const QByteArray &record);
    // The arena written whole from `bytes` (its size), the fast path.
    void writeArena(const QByteArray &bytes);
    // A batched pass's indirect commands (form 3), the fast path into the content's own indirect buffer.
    void writeBatchCommands(const char *bytes, quint32 size);

    QRhiBuffer *arena() const { return m_arena.get(); }
    QRhiBuffer *batchCommands() const { return m_batchCommands.get(); }
    const Stream *find(const QByteArray &name) const;
    int live() const;
    quint64 generation() const { return m_generation; } // a build made new buffers (the bindings name them)
    void release();
    QJsonObject stateJson() const;

private:
    QList<Stream *> m_streams;  // owned (Qt containers only)
    QSharedPointer<const RuntimeSchema> m_schema; // the schema they were built from (audit 4 H1)
    RhiOwned<QRhiBuffer> m_arena;
    RhiOwned<QRhiBuffer> m_batchCommands;
    quint32 m_arenaBytes = 0;
    quint64 m_generation = 0;
};

// --------------------------------------------------------------------------------------- ModeMeshes::sync (template)

void meshesCountUpload();

template <typename Take>
void ModeMeshes::sync(QRhi *rhi, QRhiResourceUpdateBatch *updates, const QList<ModeMesh> &drawn, Take take,
                      QStringList *lost, bool quad)
{
    m_uploaded = false;
    if (quad)
        ensureQuad(rhi, updates);                 // only for a program that draws it (none of N2.9's or N3.1's)
    // The retire path: a mesh the item no longer holds goes now.
    for (int i = 0; i < kMaxModeMeshes; ++i) {
        Gpu &gpu = m_meshes[i];
        if (gpu.name.isEmpty())
            continue;
        bool held = false;
        for (const ModeMesh &mesh : drawn)
            held = held || mesh.name == gpu.name;
        if (!held)
            releaseGpu(gpu);
    }
    for (const ModeMesh &mesh : drawn) {
        Gpu *gpu = nullptr;
        Gpu *freeSlot = nullptr;
        for (int i = 0; i < kMaxModeMeshes; ++i) {
            if (m_meshes[i].name == mesh.name)
                gpu = &m_meshes[i];
            else if (!freeSlot && m_meshes[i].name.isEmpty())
                freeSlot = &m_meshes[i];
        }
        if (gpu && gpu->generation == mesh.generation)
            continue;                             // uploaded: nothing again at rest
        const QSharedPointer<MeshImage> image = take(mesh.name);
        if (!image) {
            lost->append(QString::fromLatin1(mesh.name));
            continue;
        }
        if (!gpu)
            gpu = freeSlot;
        if (!gpu) {
            lost->append(QString::fromLatin1(mesh.name));
            continue;
        }
        upload(rhi, updates, *gpu, mesh, image, lost);
    }
}

} // namespace srpss_core
