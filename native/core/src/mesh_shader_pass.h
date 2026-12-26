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
// Its pipeline is a recipe (pipeline_recipe.h), so the compile threads make its twin ahead as they do any other's (ABI
// 92), over the same two layouts (makeMeshPipelineLayout) and through the same door (pipeline_door.h).
// Render thread only, but for the free functions before MeshBinding (any thread). Every Vulkan object of a pass goes
// through vulkan_context.h's deferred release.
#pragma once

#include "pipeline_recipe.h"

#include <rhi/qrhi.h>

#include <QtCore/QByteArray>
#include <QtCore/QJsonObject>
#include <QtCore/QList>
#include <QtCore/QRect>
#include <QtCore/QSize>
#include <QtCore/QString>

class QVulkanDeviceFunctions;

namespace srpss_core {

// False with the reason: no SPIR-V, another stage than `task` says, no triangles, a texture, a push constant or a set
// other than 0.
bool readMeshStage(const QByteArray &spirv, bool task, MeshStageInfo *out, QString *error);

// Whether the device draws mesh shaders (its facts, vulkan_context.h: enabled and its command resolved), and why not.
bool meshShadersAvailable(QRhi *rhi, QString *why);
// Whether it draws these stages: what they ask against its limits. `task` may be none (not valid).
bool meshStagesFit(QRhi *rhi, const MeshStageInfo &mesh, const MeshStageInfo &task, QString *why);
// The two layouts a mesh recipe's pipeline is made with, through the device's `functions`: a compile thread's were
// fetched when it was set up, because the instance that looks them up is every window's (createServiceRhi, job_service.h).
// False with the reason; what stands then is the caller's to destroy, as it is after true.
struct MeshPipelineLayout
{
    quint64 device = 0;
    QVulkanDeviceFunctions *functions = nullptr;
    quint64 setLayout = 0;
    quint64 layout = 0;
};
bool makeMeshPipelineLayout(QRhi *rhi, QVulkanDeviceFunctions *functions, const PipelineRecipe &recipe,
                            MeshPipelineLayout *out, QString *why);
// A twin's layouts and its pipeline (0: none): nothing was ever recorded with them, so they go at once.
void destroyMeshTwin(const MeshPipelineLayout &layout, quint64 pipeline);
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

// What a content hands over: its own part of the recipe (the stages' code and what they ask, the blends, culling, depth
// and samples), the render pass and the bindings. prepare() writes these two into the recipe.
struct MeshPipelineState
{
    PipelineRecipe recipe;
    QRhiRenderPassDescriptor *renderPass = nullptr;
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
    const PipelineRecipe &recipe() const { return m_state.recipe; } // whole after prepare()
    const QList<MeshBinding> &bindings() const { return m_state.bindings; }
    bool readsStorage() const
    {
        return !m_state.recipe.mesh.storage.isEmpty() || !m_state.recipe.task.storage.isEmpty();
    }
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
    bool hasTask() const { return m_state.recipe.task.valid; }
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
    MeshPipelineLayout m_made;
    void *m_drawMeshTasks = nullptr;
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
