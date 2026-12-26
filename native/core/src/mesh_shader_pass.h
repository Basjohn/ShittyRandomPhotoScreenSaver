// A pass's mesh-shader form (N6.7, ABI 86; Docs/Tasks/Design/N6_7_Mesh.md, Vulkan only). A geometry pass may carry a mesh
// stage and optionally a task stage as SPIR-V beside its packs ("mesh_shader": {"groups": [x, y, z], "task": bool}):
// where the device has VK_EXT_mesh_shader they draw it instead of its vertex stage, into the same target, in the same
// order, with the same fragment, bindings, blends and depth state; elsewhere the pass draws its vertex form (which may
// draw nothing). qsb and QRhi know no mesh stage, so the pipeline and its descriptor sets are the core's own, recorded
// between beginExternal and endExternal of a pass begun with ExternalContent.
//
// Rules: the mesh and task stages use only bindings the pass's packs declare; they read uniform blocks and storage,
// never a texture (QRhi readies a texture for the fragment stage only). The pass's ordinary pipeline and bindings are set
// first, so QRhi moves every texture the fragment samples to its layout before the render pass. Storage is made visible
// to the mesh stages by one barrier before the run (recordStorageBarrier).
// Render thread only, but for readMeshStage (a pure function, called at the program's parse on the GUI thread). Every
// Vulkan object goes through vulkan_context.h's deferred release.
#pragma once

#include <rhi/qrhi.h>

#include <QtCore/QByteArray>
#include <QtCore/QJsonObject>
#include <QtCore/QList>
#include <QtCore/QRect>
#include <QtCore/QSize>
#include <QtCore/QString>

class QVulkanDeviceFunctions;

namespace srpss_core {

// What a stage's SPIR-V says of itself.
struct MeshStageInfo
{
    bool valid = false;
    bool task = false;
    quint32 localSize[3] = { 1, 1, 1 };
    quint32 maxVertices = 0;                 // a mesh stage's declared outputs
    quint32 maxPrimitives = 0;
    QList<int> uniforms;                     // the bindings it reads, by kind
    QList<int> storage;
    QList<int> outputs;                      // the locations a mesh stage writes
    QJsonObject toJson() const;
};
// False with the reason: no SPIR-V, another stage than `task` says, no triangles, a texture, a push constant or a set
// other than 0.
bool readMeshStage(const QByteArray &spirv, bool task, MeshStageInfo *out, QString *error);

// Whether the device draws mesh shaders (its facts, vulkan_context.h: enabled and its command resolved), and why not.
bool meshShadersAvailable(QRhi *rhi, QString *why);
// The process's counts: draws, workgroups started, pipelines made, passes that drew their vertex form instead.
QJsonObject meshShaderCountsJson();
void countMeshVertexForm();

// One resource of the pass at a binding, as its set layout holds it.
struct MeshBinding
{
    enum class Kind { UniformDynamic, Storage, Texture };
    int binding = -1;
    Kind kind = Kind::UniformDynamic;
    quint32 range = 0;                       // a uniform block's bytes
    // A texture's sampler state, QRhi's own values for the same declaration.
    QRhiSampler::Filter filter = QRhiSampler::Linear;
    QRhiSampler::Filter mipFilter = QRhiSampler::None;
    QRhiSampler::AddressMode wrap = QRhiSampler::ClampToEdge;
    QRhiSampler::CompareOp compare = QRhiSampler::Never;
};
// What stands at that binding this record.
struct MeshValue
{
    QRhiBuffer *buffer = nullptr;
    quint32 offset = 0;                      // a uniform block's dynamic offset
    QRhiTexture *texture = nullptr;
};

struct MeshPipelineState
{
    QByteArray mesh;
    QByteArray task;                         // empty: none
    MeshStageInfo meshInfo;
    MeshStageInfo taskInfo;
    QByteArray fragment;                     // the fragment pack's own SPIR-V
    QRhiRenderPassDescriptor *renderPass = nullptr;
    int samples = 1;
    QList<QRhiGraphicsPipeline::TargetBlend> blends;
    QRhiGraphicsPipeline::CullMode cull = QRhiGraphicsPipeline::None;
    QRhiGraphicsPipeline::FrontFace front = QRhiGraphicsPipeline::CCW;
    bool depthTest = false;
    bool depthWrite = false;
    QRhiGraphicsPipeline::CompareOp depthOp = QRhiGraphicsPipeline::Less;
    int depthBias = 0;
    float depthSlopeBias = 0.0f;
    QList<MeshBinding> bindings;
};

class MeshShaderPass
{
public:
    MeshShaderPass() = default;
    ~MeshShaderPass();
    MeshShaderPass(const MeshShaderPass &) = delete;
    MeshShaderPass &operator=(const MeshShaderPass &) = delete;

    // The build: the stages checked against the device's limits, the set layout, sets and samplers made. The pipeline
    // itself is a warm-up unit (create()).
    bool prepare(QRhi *rhi, const MeshPipelineState &state, QString *error);
    bool create();
    bool ready() const { return m_pipeline != 0; }
    // Why create() failed, for the build's reason.
    QString failure() const { return m_failure; }
    const QList<MeshBinding> &bindings() const { return m_state.bindings; }
    bool readsStorage() const { return !m_state.meshInfo.storage.isEmpty() || !m_state.taskInfo.storage.isEmpty(); }
    // 0 where the groups fit the device, else the count that does not and (`held`) the limit.
    quint64 groupsOverLimit(const quint32 groups[3], quint64 *held) const;
    // Inside a pass begun with ExternalContent, after the pass's ordinary pipeline and bindings were set. `values` in
    // bindings()' order; `viewport` and `scissor` as QRhi takes them (rows from the bottom), `target` the pass's pixels.
    // `objects`: a number that changes when any texture or storage buffer among the values may have been made again.
    bool draw(QRhi *rhi, QRhiCommandBuffer *cb, const QList<MeshValue> &values, const quint32 groups[3],
              const QRect &viewport, const QRect &scissor, const QSize &target, quint64 objects, qint64 edge,
              QString *error);
    // Outside any pass, the record's uploads flushed: what was written to storage is visible to the mesh stages.
    static bool recordStorageBarrier(QRhi *rhi, QRhiCommandBuffer *cb, bool task);
    bool hasTask() const { return !m_state.task.isEmpty(); }
    void release(qint64 edge);

private:
    // `objects` is draw()'s when the view was made or the set written: a freed handle's number may be used again, for an
    // image inside the same QRhiTexture too, while the pass draws nothing.
    struct View
    {
        quint64 image = 0;
        quint64 view = 0;
        quint64 objects = 0;
    };
    struct Slot
    {
        quint64 set = 0;
        QList<quint64> holds;                // the handles its descriptors were written with, in bindings()' order
        quint64 objects = 0;
    };
    bool ensureView(int index, QRhiTexture *texture, quint64 objects, qint64 edge, QString *error);
    void retire(int kind, quint64 handle, qint64 edge) const;

    MeshPipelineState m_state;
    quint64 m_device = 0;
    QVulkanDeviceFunctions *m_functions = nullptr;
    void *m_drawMeshTasks = nullptr;
    quint64 m_setLayout = 0;
    quint64 m_layout = 0;
    quint64 m_pool = 0;
    quint64 m_pipeline = 0;
    QList<quint64> m_samplers;               // in bindings()' order, 0 where the binding is no texture
    QList<View> m_views;
    QList<Slot> m_slots;
    QString m_failure;
    quint64 m_maxGroups[3] = {};
    quint64 m_maxGroupsTotal = 0;
};

} // namespace srpss_core
