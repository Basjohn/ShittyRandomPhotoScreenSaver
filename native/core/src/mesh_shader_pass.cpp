#include "mesh_shader_pass.h"

#include "frame_work.h"
#include "gpu_timer.h" // count_scene_passes: a mesh draw holds its own queries
#include "pipeline_door.h"
#include "vulkan_context.h"

#include <rhi/qrhi_platform.h>

#include <QtCore/QAtomicInteger>
#include <QtCore/QHash>
#include <QtCore/QJsonArray>
#include <QtCore/QSet>
#include <QtCore/QVarLengthArray>
// ABI 95: QRhi's own record of a texture's and a buffer's last use (QVkTexture, QVkBuffer: usageState and
// lastActiveFrameSlot), which a raw read must keep true. Qt6::GuiPrivate, pinned to PySide6's exact Qt like every QRhi
// use; only their data is touched, nothing of theirs is called.
#include <QtGui/private/qrhivulkan_p.h>
#include <QtGui/QVulkanFunctions>
#include <QtGui/QVulkanInstance>

#include <vulkan/vulkan.h>

#include <algorithm>
#include <cstring>

namespace srpss_core {

namespace {

QAtomicInteger<qint64> g_draws { 0 };
QAtomicInteger<qint64> g_groups { 0 };
QAtomicInteger<qint64> g_pipelines { 0 };
QAtomicInteger<qint64> g_vertexForms { 0 };
QAtomicInteger<int> g_skipReadsReady { 0 }; // harness only (setSkipMeshReadsReady)

VkDevice deviceOf(quint64 handle)
{
    return reinterpret_cast<VkDevice>(quintptr(handle));
}

template <typename Handle>
Handle vk(quint64 handle)
{
    return reinterpret_cast<Handle>(quintptr(handle));
}

template <typename Handle>
quint64 raw(Handle handle)
{
    return quint64(reinterpret_cast<quintptr>(handle));
}

VkFormat viewFormat(QRhiTexture *texture)
{
    const bool srgb = texture->flags().testFlag(QRhiTexture::sRGB);
    switch (texture->format()) {
    case QRhiTexture::RGBA8:
        return srgb ? VK_FORMAT_R8G8B8A8_SRGB : VK_FORMAT_R8G8B8A8_UNORM;
    case QRhiTexture::R8:
        return VK_FORMAT_R8_UNORM;
    case QRhiTexture::R16F:
        return VK_FORMAT_R16_SFLOAT;
    case QRhiTexture::R32F:
        return VK_FORMAT_R32_SFLOAT;
    case QRhiTexture::RGBA16F:
        return VK_FORMAT_R16G16B16A16_SFLOAT;
    case QRhiTexture::RGBA32F:
        return VK_FORMAT_R32G32B32A32_SFLOAT;
    case QRhiTexture::D32F:
        return VK_FORMAT_D32_SFLOAT;
    default:
        return VK_FORMAT_UNDEFINED;
    }
}

VkImageAspectFlags aspectOf(QRhiTexture *texture)
{
    return texture->format() == QRhiTexture::D32F ? VK_IMAGE_ASPECT_DEPTH_BIT : VK_IMAGE_ASPECT_COLOR_BIT;
}

// QRhi's stage bits, and the core's two after them, are Vulkan's; so is the order of a sampler's comparisons.
static_assert(int(QRhiShaderResourceBinding::FragmentStage) == int(VK_SHADER_STAGE_FRAGMENT_BIT));
static_assert(1 << kTaskStage == int(VK_SHADER_STAGE_TASK_BIT_EXT) && 1 << kMeshStage == int(VK_SHADER_STAGE_MESH_BIT_EXT));
static_assert(int(QRhiSampler::Never) == int(VK_COMPARE_OP_NEVER) && int(QRhiSampler::Less) == int(VK_COMPARE_OP_LESS)
              && int(QRhiSampler::LessOrEqual) == int(VK_COMPARE_OP_LESS_OR_EQUAL)
              && int(QRhiSampler::GreaterOrEqual) == int(VK_COMPARE_OP_GREATER_OR_EQUAL)
              && int(QRhiSampler::Always) == int(VK_COMPARE_OP_ALWAYS));

VkFilter filterOf(QRhiSampler::Filter filter)
{
    return filter == QRhiSampler::Nearest ? VK_FILTER_NEAREST : VK_FILTER_LINEAR;
}

VkSamplerAddressMode wrapOf(QRhiSampler::AddressMode wrap)
{
    switch (wrap) {
    case QRhiSampler::Repeat: return VK_SAMPLER_ADDRESS_MODE_REPEAT;
    case QRhiSampler::Mirror: return VK_SAMPLER_ADDRESS_MODE_MIRRORED_REPEAT;
    default: return VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    }
}

const QRhiVulkanNativeHandles *handlesOf(QRhi *rhi)
{
    return rhi && rhi->backend() == QRhi::Vulkan ? static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles())
                                                 : nullptr;
}

QJsonObject meshFacts(QRhi *rhi)
{
    const QRhiVulkanNativeHandles *handles = handlesOf(rhi);
    return handles && handles->dev ? vulkanDeviceFacts(raw(handles->dev)).value(QLatin1String("mesh_shader")).toObject()
                                   : QJsonObject();
}

QJsonArray numbers(const QList<int> &list)
{
    QJsonArray out;
    for (const int n : list)
        out.append(n);
    return out;
}

// What the readers below take from a stage's SPIR-V. (The first two are no members of the third: compilers do not agree
// on a member's own defaults inside its class.)
struct CodeDecorated
{
    int binding = -1;
    int set = 0;
    int location = -1;
    int builtIn = -1;
    bool perPrimitive = false;
};
struct CodeVariable
{
    quint32 type;
    quint32 id;
    quint32 storage;
};
struct StageCode
{
    int entries = 0;
    quint32 model = ~0u;                     // the entry point's kind; ~0u where it is not named main
    QHash<quint32, QList<quint32>> modes;    // its execution modes with their numbers
    QHash<quint32, CodeDecorated> decorated;
    QList<CodeVariable> variables;
    QHash<quint32, quint32> pointees;        // a pointer type's own type
    QHash<quint32, quint32> sampledImages;   // a combined sampler type's image type
    QHash<quint32, int> dimensions;          // an image type's, as MeshTexture has them; 0: none it may have
    QSet<quint32> comparing;                 // the image types read with a comparison
    QList<quint64> positions;                // what holds the built-in position, a variable or a block's member
    QList<quint64> invariants;               // what is declared invariant
    bool discards = false;
};

constexpr quint32 kInput = 1, kOutput = 3, kUniform = 2, kUniformConstant = 0, kPushConstant = 9, kStorageBuffer = 12;

bool readStageCode(const QByteArray &spirv, const QString &what, StageCode *out, QString *error)
{
    // SPIR-V: five header words, then instructions (their word count in the high half of the first word).
    constexpr quint32 kMagic = 0x07230203u;
    const qsizetype words = spirv.size() / 4;
    quint32 magic = 0;
    if (words >= 6)
        std::memcpy(&magic, spirv.constData(), sizeof(magic));
    if (spirv.size() % 4 != 0 || magic != kMagic) {
        *error = QStringLiteral("its %1 is no SPIR-V").arg(what);
        return false;
    }
    QList<quint32> code(words);
    std::memcpy(code.data(), spirv.constData(), size_t(spirv.size()));
    // A variable (no member) or a block's member, as one number.
    const auto place = [](quint32 id, quint32 member) { return quint64(id) << 32 | member; };
    const auto decorate = [out, &place](quint32 id, quint32 member, const quint32 *decoration, quint32 count) {
        CodeDecorated &d = out->decorated[id];
        const bool whole = member == ~0u;
        switch (decoration[0]) {
        case 11:                                                     // BuiltIn: Position is 0
            if (count > 1 && decoration[1] == 0)
                out->positions.append(place(id, member));
            if (whole && count > 1)
                d.builtIn = int(decoration[1]);
            break;
        case 18:                                                     // Invariant
            out->invariants.append(place(id, member));
            break;
        case 30:                                                     // Location
            if (whole && count > 1)
                d.location = int(decoration[1]);
            break;
        case 33:                                                     // Binding
            if (whole && count > 1)
                d.binding = int(decoration[1]);
            break;
        case 34:                                                     // DescriptorSet
            if (whole && count > 1)
                d.set = int(decoration[1]);
            break;
        case 5271:                                                   // PerPrimitiveEXT
            d.perPrimitive = d.perPrimitive || whole;
            break;
        default:
            break;
        }
    };
    for (qsizetype at = 5; at < words;) {
        const quint32 count = code.at(at) >> 16;
        const quint32 op = code.at(at) & 0xffffu;
        if (count == 0 || at + qsizetype(count) > words) {
            *error = QStringLiteral("its %1's SPIR-V is cut short").arg(what);
            return false;
        }
        const quint32 *word = code.constData() + at;
        if (op == 15 && count >= 4) {                                // OpEntryPoint
            ++out->entries;
            out->model = std::strncmp(reinterpret_cast<const char *>(word + 3), "main", size_t(count - 3) * 4) == 0
                ? word[1] : ~0u;
        } else if (op == 16 && count >= 3) {                         // OpExecutionMode
            out->modes.insert(word[2], QList<quint32>(word + 3, word + count));
        } else if (op == 25 && count >= 8) {                         // OpTypeImage: 2D 1, 3D 2, a cube 3
            const quint32 dim = word[3];
            const bool plain = word[5] == 0 && word[6] == 0;         // no array, not multisampled
            out->dimensions.insert(word[1], !plain ? 0 : dim == 1 ? 2 : dim == 2 ? 3 : dim == 3 ? 6 : 0);
            if (word[4] == 1)                                        // Depth
                out->comparing.insert(word[1]);
        } else if (op == 27 && count >= 3) {                         // OpTypeSampledImage
            out->sampledImages.insert(word[1], word[2]);
        } else if (op == 32 && count >= 4) {                         // OpTypePointer
            out->pointees.insert(word[1], word[3]);
        } else if (op == 59 && count >= 4) {                         // OpVariable
            out->variables.append(CodeVariable { word[1], word[2], word[3] });
        } else if (op == 71 && count >= 3) {                         // OpDecorate
            decorate(word[1], ~0u, word + 2, count - 2);
        } else if (op == 72 && count >= 4) {                         // OpMemberDecorate
            decorate(word[1], word[2], word + 3, count - 3);
        } else if (op == 252 || op == 4416 || op == 5380) {          // OpKill, OpTerminateInvocation, OpDemote...
            out->discards = true;
        }
        at += count;
    }
    return true;
}

} // namespace

bool MeshStageInfo::reads(int binding) const
{
    const auto here = [binding](const MeshTexture &t) { return t.binding == binding; };
    return uniforms.contains(binding) || storage.contains(binding)
        || std::any_of(textures.cbegin(), textures.cend(), here);
}

QJsonObject MeshStageInfo::toJson() const
{
    QJsonArray read;
    for (const MeshTexture &t : textures)
        read.append(t.binding);
    const QJsonArray size { double(localSize[0]), double(localSize[1]), double(localSize[2]) };
    return { { QStringLiteral("local_size"), size },
             { QStringLiteral("max_vertices"), double(maxVertices) },
             { QStringLiteral("max_primitives"), double(maxPrimitives) },
             { QStringLiteral("uniforms"), numbers(uniforms) },
             { QStringLiteral("storage"), numbers(storage) },
             { QStringLiteral("textures"), read },
             { QStringLiteral("outputs"), numbers(outputs) },
             { QStringLiteral("per_triangle"), numbers(perTriangle) },
             { QStringLiteral("invariant"), invariant } };
}

bool readMeshStage(const QByteArray &spirv, bool task, MeshStageInfo *out, QString *error)
{
    const QString what = task ? QStringLiteral("task stage") : QStringLiteral("mesh stage");
    StageCode code;
    if (!readStageCode(spirv, what, &code, error))
        return false;
    MeshStageInfo info;
    info.task = task;
    const QList<quint32> size = code.modes.value(17);                // LocalSize
    if (code.entries != 1 || code.model != (task ? 5364u : 5365u) || size.size() < 3) {
        *error = QStringLiteral("its %1 is not one %1 named main with a fixed workgroup size").arg(what);
        return false;
    }
    std::copy_n(size.cbegin(), 3, info.localSize);
    info.maxVertices = code.modes.value(26).value(0);                // OutputVertices
    info.maxPrimitives = code.modes.value(5270).value(0);            // OutputPrimitivesEXT
    const bool triangles = code.modes.contains(5298);                // OutputTrianglesEXT
    if (!task && (!triangles || info.maxVertices == 0 || info.maxPrimitives == 0)) {
        *error = QStringLiteral("its mesh stage does not put out triangles");
        return false;
    }
    for (const CodeVariable &v : std::as_const(code.variables)) {
        const CodeDecorated d = code.decorated.value(v.id);
        const bool resource = v.storage == kUniformConstant || v.storage == kUniform || v.storage == kStorageBuffer;
        if (v.storage == kPushConstant || (resource && (d.set != 0 || d.binding < 0))) {
            *error = QStringLiteral("its %1 reads a push constant or a resource of no binding in set 0: it reads the "
                                    "pass's uniform blocks, storage and textures only").arg(what);
            return false;
        }
        if (v.storage == kUniformConstant) {
            const quint32 image = code.sampledImages.value(code.pointees.value(v.type));
            const MeshTexture texture { d.binding, code.dimensions.value(image), code.comparing.contains(image) };
            if (!texture.dimensions) {
                *error = QStringLiteral("its %1 reads something at binding %2 that is no sampler2D, sampler3D or "
                                        "samplerCube").arg(what).arg(d.binding);
                return false;
            }
            info.textures.append(texture);
        } else if (v.storage == kUniform) {
            info.uniforms.append(d.binding);
        } else if (v.storage == kStorageBuffer) {
            info.storage.append(d.binding);
        } else if (v.storage == kOutput && !task && d.location >= 0) {
            info.outputs.append(d.location);
            if (d.perPrimitive)
                info.perTriangle.append(d.location);
        }
    }
    info.invariant = !code.positions.isEmpty()
        && std::all_of(code.positions.cbegin(), code.positions.cend(),
                       [&code](quint64 position) { return code.invariants.contains(position); });
    info.valid = true;
    *out = info;
    return true;
}

bool readMeshFragment(const QByteArray &spirv, MeshFragmentInfo *out, QString *error)
{
    StageCode code;
    if (!readStageCode(spirv, QStringLiteral("fragment stage"), &code, error))
        return false;
    MeshFragmentInfo info;
    info.discards = code.discards;
    for (const CodeVariable &v : std::as_const(code.variables)) {
        const CodeDecorated d = code.decorated.value(v.id);
        if (v.storage == kInput && d.perPrimitive && d.location >= 0)
            info.perTriangle.append(d.location);
        if (v.storage == kOutput && d.builtIn == 20)                 // SampleMask: samples of its own choice
            info.discards = true;
    }
    info.testsEarly = code.modes.contains(9);                        // EarlyFragmentTests
    info.writesDepth = code.modes.contains(12);                      // DepthReplacing
    *out = info;
    return true;
}

bool meshShadersAvailable(QRhi *rhi, QString *why)
{
    if (!handlesOf(rhi)) {
        *why = QStringLiteral("mesh shaders need the Vulkan backend");
        return false;
    }
    const QJsonObject facts = meshFacts(rhi);
    if (facts.value(QLatin1String("available")).toBool())
        return true;
    *why = facts.value(QLatin1String("why_unavailable")).toString(QStringLiteral("the device has no recorded facts"));
    return false;
}

bool meshStagesFit(QRhi *rhi, const MeshStageInfo &mesh, const MeshStageInfo &task, QString *why)
{
    if (!meshShadersAvailable(rhi, why))
        return false;
    const QJsonObject limits = meshFacts(rhi).value(QLatin1String("limits")).toObject();
    const auto limit = [&limits](const char *name) { return quint64(limits.value(QLatin1String(name)).toDouble()); };
    const auto over = [why](const char *what, quint64 asked, quint64 held) {
        if (asked <= held)
            return false;
        *why = QStringLiteral("its %1 is %2 and the device's limit %3").arg(QLatin1String(what)).arg(asked).arg(held);
        return true;
    };
    const auto stageOver = [&](const MeshStageInfo &info, const char *stage) {
        const QJsonArray size = limits.value(QStringLiteral("max_%1_work_group_size").arg(QLatin1String(stage))).toArray();
        quint64 all = 1;
        for (int a = 0; a < 3; ++a) {
            if (over("workgroup size", info.localSize[a], quint64(size.at(a).toDouble())))
                return true;
            all *= info.localSize[a];
        }
        const QByteArray invocations = QByteArrayLiteral("max_") + stage + QByteArrayLiteral("_work_group_invocations");
        return over("workgroup", all, limit(invocations.constData()));
    };
    return !stageOver(mesh, "mesh") && !(task.valid && stageOver(task, "task"))
        && !over("mesh's vertices", mesh.maxVertices, limit("max_mesh_output_vertices"))
        && !over("mesh's triangles", mesh.maxPrimitives, limit("max_mesh_output_primitives"));
}

bool makeMeshPipelineLayout(QRhi *rhi, QVulkanDeviceFunctions *functions, const PipelineRecipe &recipe,
                            MeshPipelineLayout *out, QString *why)
{
    const QRhiVulkanNativeHandles *handles = handlesOf(rhi);
    *out = MeshPipelineLayout();
    if (!handles || !functions) {
        *why = QStringLiteral("mesh shaders need the Vulkan backend");
        return false;
    }
    out->device = raw(handles->dev);
    out->functions = functions;
    QVarLengthArray<VkDescriptorSetLayoutBinding, 24> entries;
    for (const RecipeBinding &b : recipe.bindings) {
        VkDescriptorSetLayoutBinding entry = {};
        entry.binding = quint32(b.binding);
        entry.descriptorCount = quint32(b.count);
        entry.stageFlags = VkShaderStageFlags(b.stages);
        switch (QRhiShaderResourceBinding::Type(b.type)) {
        case QRhiShaderResourceBinding::UniformBuffer:
            entry.descriptorType = b.dynamicOffset ? VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC
                                                   : VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;
            break;
        case QRhiShaderResourceBinding::BufferLoad:
        case QRhiShaderResourceBinding::BufferStore:
        case QRhiShaderResourceBinding::BufferLoadStore:
            entry.descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
            break;
        case QRhiShaderResourceBinding::SampledTexture:
            entry.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
            break;
        default:
            *why = QStringLiteral("binding %1: type %2 is none of a mesh pass's").arg(b.binding).arg(b.type);
            return false;
        }
        entries.append(entry);
    }
    const auto failed = [why](VkResult result, const char *what) {
        if (result == VK_SUCCESS)
            return false;
        *why = QStringLiteral("its %1 could not be made (VkResult %2)").arg(QLatin1String(what)).arg(int(result));
        return true;
    };
    VkDescriptorSetLayoutCreateInfo setInfo = {};
    setInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
    setInfo.bindingCount = quint32(entries.size());
    setInfo.pBindings = entries.constData();
    VkDescriptorSetLayout setLayout = VK_NULL_HANDLE;
    if (failed(out->functions->vkCreateDescriptorSetLayout(handles->dev, &setInfo, nullptr, &setLayout), "set layout"))
        return false;
    out->setLayout = raw(setLayout);
    VkPipelineLayoutCreateInfo layoutInfo = {};
    layoutInfo.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO;
    layoutInfo.setLayoutCount = 1;
    layoutInfo.pSetLayouts = &setLayout;
    VkPipelineLayout layout = VK_NULL_HANDLE;
    if (failed(out->functions->vkCreatePipelineLayout(handles->dev, &layoutInfo, nullptr, &layout), "pipeline layout"))
        return false;
    out->layout = raw(layout);
    return true;
}

void destroyMeshTwin(const MeshPipelineLayout &layout, quint64 pipeline)
{
    if (!layout.functions)
        return;
    const VkDevice device = deviceOf(layout.device);
    layout.functions->vkDestroyPipeline(device, vk<VkPipeline>(pipeline), nullptr);
    layout.functions->vkDestroyPipelineLayout(device, vk<VkPipelineLayout>(layout.layout), nullptr);
    layout.functions->vkDestroyDescriptorSetLayout(device, vk<VkDescriptorSetLayout>(layout.setLayout), nullptr);
}

QJsonObject meshShaderCountsJson()
{
    return { { QStringLiteral("draws"), double(g_draws.loadAcquire()) },
             { QStringLiteral("workgroups"), double(g_groups.loadAcquire()) },
             { QStringLiteral("pipelines"), double(g_pipelines.loadAcquire()) },
             { QStringLiteral("vertex_forms"), double(g_vertexForms.loadAcquire()) } };
}

void countMeshVertexForm()
{
    g_vertexForms.fetchAndAddRelaxed(1);
}

MeshShaderPass::~MeshShaderPass()
{
    release(0);
}

void MeshShaderPass::retire(int kind, quint64 handle, qint64 edge) const
{
    if (!handle || !m_made.functions || !m_made.device)
        return;
    RawVulkanObject object;
    object.device = m_made.device;
    object.functions = m_made.functions;
    object.kind = RawVulkanKind(kind);
    object.handle = handle;
    deferRawVulkanDestroy(object, edge);
}

void MeshShaderPass::release(qint64 edge)
{
    if (m_pipeline)
        pipelineGone(this);
    retire(int(RawVulkanKind::Pipeline), m_pipeline, edge);
    retire(int(RawVulkanKind::PipelineLayout), m_made.layout, edge);
    retire(int(RawVulkanKind::DescriptorPool), m_pool, edge); // its sets go with it
    retire(int(RawVulkanKind::DescriptorSetLayout), m_made.setLayout, edge);
    for (const View &view : m_views)
        retire(int(RawVulkanKind::ImageView), view.view, edge);
    for (const quint64 sampler : m_samplers)
        retire(int(RawVulkanKind::Sampler), sampler, edge);
    m_pipeline = m_made.layout = m_pool = m_made.setLayout = 0;
    m_views.clear();
    m_samplers.clear();
    m_slots.clear();
}

bool MeshShaderPass::prepare(QRhi *rhi, const MeshPipelineState &state, QString *error)
{
    release(0);
    // What the stages ask against what the device gives, before any pipeline exists.
    if (!meshStagesFit(rhi, state.recipe.mesh, state.recipe.task, error))
        return false;
    const QRhiVulkanNativeHandles *handles = handlesOf(rhi);
    m_state = state;
    const auto deviceProc = reinterpret_cast<PFN_vkGetDeviceProcAddr>(handles->inst->getInstanceProcAddr("vkGetDeviceProcAddr"));
    m_drawMeshTasks = deviceProc ? reinterpret_cast<void *>(deviceProc(handles->dev, "vkCmdDrawMeshTasksEXT")) : nullptr;
    if (!m_drawMeshTasks) {
        *error = QStringLiteral("the device's mesh draw command does not resolve");
        return false;
    }
    const QString first = hasTask() ? QStringLiteral("task") : QStringLiteral("mesh");
    const QJsonObject limits = meshFacts(rhi).value(QLatin1String("limits")).toObject();
    const QJsonArray groups = limits.value(QStringLiteral("max_%1_work_group_count").arg(first)).toArray();
    for (int a = 0; a < 3; ++a)
        m_maxGroups[a] = quint64(groups.at(a).toDouble());
    m_maxGroupsTotal = quint64(limits.value(QStringLiteral("max_%1_work_group_total_count").arg(first)).toDouble());

    // The set: one layout, one set a frame slot, written when what it names changes. Dynamic offsets go in the order of
    // their bindings, so the bindings stand in it: those one of its stages reads, and no other.
    const bool shaded = std::any_of(state.recipe.stages.cbegin(), state.recipe.stages.cend(), [](const RecipeStage &s) {
        return s.type == int(QRhiShaderStage::Fragment);
    });
    const auto readBy = [this, shaded](const MeshBinding &b) {
        return (shaded && b.fragment ? quint32(QRhiShaderResourceBinding::FragmentStage) : 0u)
            | (m_state.recipe.mesh.reads(b.binding) ? 1u << kMeshStage : 0u)
            | (hasTask() && m_state.recipe.task.reads(b.binding) ? 1u << kTaskStage : 0u);
    };
    m_state.bindings.removeIf([&readBy](const MeshBinding &b) { return readBy(b) == 0; });
    std::sort(m_state.bindings.begin(), m_state.bindings.end(),
              [](const MeshBinding &a, const MeshBinding &b) { return a.binding < b.binding; });
    const VkDevice device = handles->dev;
    const int slotCount = qMax(1, rhi->resourceLimit(QRhi::FramesInFlight));
    PipelineRecipe &recipe = m_state.recipe;
    recipe.kind = PipelineKind::Mesh;
    recipe.backend = int(rhi->backend());
    recipe.renderPass = m_state.renderPass->serializedFormat();
    recipe.bindings.clear();
    quint32 perKind[3] = {};
    for (const MeshBinding &b : std::as_const(m_state.bindings)) {
        RecipeBinding entry;
        entry.binding = b.binding;
        entry.type = b.kind == MeshBinding::Kind::UniformDynamic ? int(QRhiShaderResourceBinding::UniformBuffer)
            : b.kind == MeshBinding::Kind::Storage               ? int(QRhiShaderResourceBinding::BufferLoadStore)
                                                                 : int(QRhiShaderResourceBinding::SampledTexture);
        entry.dynamicOffset = b.kind == MeshBinding::Kind::UniformDynamic;
        entry.stages = readBy(b);
        recipe.bindings.append(entry);
        ++perKind[int(b.kind)];
    }
    keyRecipe(&recipe);
    recipe.usable = true;
    const auto failed = [this, error](VkResult result, const char *what) {
        if (result == VK_SUCCESS)
            return false;
        *error = QStringLiteral("its %1 could not be made (VkResult %2)").arg(QLatin1String(what)).arg(int(result));
        release(0);
        return true;
    };
    QVulkanDeviceFunctions *const functions = handles->inst->deviceFunctions(device);
    if (!makeMeshPipelineLayout(rhi, functions, recipe, &m_made, error)) {
        release(0);
        return false;
    }
    const VkDescriptorSetLayout setLayout = vk<VkDescriptorSetLayout>(m_made.setLayout);
    QVarLengthArray<VkDescriptorPoolSize, 3> sizes;
    const VkDescriptorType types[3] = { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
                                        VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER };
    for (int k = 0; k < 3; ++k) {
        if (perKind[k])
            sizes.append({ types[k], perKind[k] * quint32(slotCount) });
    }
    m_slots.resize(slotCount);
    if (!recipe.bindings.isEmpty()) {
        VkDescriptorPoolCreateInfo poolInfo = {};
        poolInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO;
        poolInfo.maxSets = quint32(slotCount);
        poolInfo.poolSizeCount = quint32(sizes.size());
        poolInfo.pPoolSizes = sizes.constData();
        VkDescriptorPool pool = VK_NULL_HANDLE;
        if (failed(functions->vkCreateDescriptorPool(device, &poolInfo, nullptr, &pool), "descriptor pool"))
            return false;
        m_pool = raw(pool);
        for (Slot &slot : m_slots) {
            VkDescriptorSetAllocateInfo allocate = {};
            allocate.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO;
            allocate.descriptorPool = pool;
            allocate.descriptorSetCount = 1;
            allocate.pSetLayouts = &setLayout;
            VkDescriptorSet set = VK_NULL_HANDLE;
            if (failed(functions->vkAllocateDescriptorSets(device, &allocate, &set), "descriptor set"))
                return false;
            slot.set = raw(set);
        }
    }
    m_views.resize(m_state.bindings.size());
    m_samplers.fill(0, m_state.bindings.size());
    for (qsizetype i = 0; i < m_state.bindings.size(); ++i) {
        const MeshBinding &b = m_state.bindings.at(i);
        if (b.kind != MeshBinding::Kind::Texture)
            continue;
        VkSamplerCreateInfo info = {};
        info.sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO;
        info.magFilter = info.minFilter = filterOf(b.filter);
        info.mipmapMode = b.mipFilter == QRhiSampler::Linear ? VK_SAMPLER_MIPMAP_MODE_LINEAR : VK_SAMPLER_MIPMAP_MODE_NEAREST;
        info.addressModeU = info.addressModeV = info.addressModeW = wrapOf(b.wrap);
        info.maxAnisotropy = 1.0f;
        info.compareEnable = b.compare != QRhiSampler::Never;
        info.compareOp = VkCompareOp(int(b.compare));
        info.maxLod = b.mipFilter == QRhiSampler::None ? 0.25f : 1000.0f; // QRhi's own
        VkSampler sampler = VK_NULL_HANDLE;
        if (failed(functions->vkCreateSampler(device, &info, nullptr, &sampler), "sampler"))
            return false;
        m_samplers[i] = raw(sampler);
    }
    return true;
}

bool MeshShaderPass::create()
{
    m_failure.clear();
    if (!m_made.layout || !m_state.renderPass) {
        m_failure = QStringLiteral("nothing was prepared");
        return false;
    }
    m_pipeline = createMeshPipeline(m_state.recipe, m_made, m_state.renderPass, this, &m_failure);
    if (!m_pipeline)
        return false;
    g_pipelines.fetchAndAddRelaxed(1);
    return true;
}

quint64 MeshShaderPass::groupsOverLimit(const quint32 groups[3], quint64 *held) const
{
    quint64 all = 1;
    for (int a = 0; a < 3; ++a) {
        if (groups[a] > m_maxGroups[a]) {
            *held = m_maxGroups[a];
            return groups[a];
        }
        all *= groups[a];
    }
    *held = m_maxGroupsTotal;
    return all > m_maxGroupsTotal ? all : 0;
}

bool MeshShaderPass::ensureView(int index, QRhiTexture *texture, quint64 objects, qint64 edge, QString *error)
{
    View &view = m_views[index];
    const quint64 image = quint64(texture->nativeTexture().object);
    if (view.view && view.image == image && view.objects == objects)
        return true;
    retire(int(RawVulkanKind::ImageView), view.view, edge);
    view = View();
    const QRhiTexture::Flags flags = texture->flags();
    VkImageViewCreateInfo info = {};
    info.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
    info.image = vk<VkImage>(image);
    info.viewType = flags.testFlag(QRhiTexture::ThreeDimensional) ? VK_IMAGE_VIEW_TYPE_3D
        : flags.testFlag(QRhiTexture::CubeMap)                    ? VK_IMAGE_VIEW_TYPE_CUBE
                                                                  : VK_IMAGE_VIEW_TYPE_2D;
    info.format = viewFormat(texture);
    info.subresourceRange.aspectMask = aspectOf(texture);
    info.subresourceRange.levelCount = VK_REMAINING_MIP_LEVELS;
    info.subresourceRange.layerCount = flags.testFlag(QRhiTexture::CubeMap) ? 6 : 1;
    VkImageView made = VK_NULL_HANDLE;
    const VkResult result = info.format == VK_FORMAT_UNDEFINED
        ? VK_ERROR_FORMAT_NOT_SUPPORTED
        : m_made.functions->vkCreateImageView(deviceOf(m_made.device), &info, nullptr, &made);
    if (result != VK_SUCCESS || !made) {
        *error = QStringLiteral("could not make a view of '%1' (VkResult %2)")
                     .arg(QString::fromLatin1(texture->name())).arg(int(result));
        return false;
    }
    view.image = image;
    view.objects = objects;
    view.view = raw(made);
    return true;
}

bool MeshShaderPass::draw(QRhi *rhi, QRhiCommandBuffer *cb, const QList<MeshValue> &values, const quint32 groups[3],
                          const QRect &viewport, const QRect &scissor, const QSize &target, quint64 objects,
                          qint64 edge, QString *error)
{
    if (!m_pipeline || values.size() != m_state.bindings.size() || m_slots.isEmpty()) {
        *error = QStringLiteral("has no mesh pipeline to draw with");
        return false;
    }
    Slot &slot = m_slots[rhi->currentFrameSlot() % m_slots.size()];
    QVarLengthArray<quint64, 24> now;
    QVarLengthArray<quint32, 4> offsets;
    for (int i = 0; i < int(values.size()); ++i) {
        const MeshValue &value = values.at(i);
        quint64 handle = 0;
        if (m_state.bindings.at(i).kind == MeshBinding::Kind::Texture) {
            if (value.texture && !ensureView(i, value.texture, objects, edge, error))
                return false;
            handle = value.texture ? m_views.at(i).view : 0;
        } else if (value.buffer) {
            const QRhiBuffer::NativeBuffer native = value.buffer->nativeBuffer();
            const int at = native.slotCount > 0 ? rhi->currentFrameSlot() % native.slotCount : 0; // 0 slots: one buffer
            if (native.objects[at])
                handle = raw(*static_cast<const VkBuffer *>(native.objects[at]));
            if (m_state.bindings.at(i).kind == MeshBinding::Kind::UniformDynamic)
                offsets.append(value.offset);
        }
        if (!handle) {
            *error = QStringLiteral("has nothing at binding %1").arg(m_state.bindings.at(i).binding);
            return false;
        }
        now.append(handle);
    }
    if (slot.objects != objects || slot.holds.size() != now.size()
        || !std::equal(now.cbegin(), now.cend(), slot.holds.cbegin())) {
        // The slot's last frame is done (QRhi waited for it at this frame's begin), so its set may be written.
        QVarLengthArray<VkDescriptorBufferInfo, 24> buffers(now.size());
        QVarLengthArray<VkDescriptorImageInfo, 24> images(now.size());
        QVarLengthArray<VkWriteDescriptorSet, 24> writes;
        for (int i = 0; i < int(now.size()); ++i) {
            const MeshBinding &b = m_state.bindings.at(i);
            VkWriteDescriptorSet write = {};
            write.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
            write.dstSet = vk<VkDescriptorSet>(slot.set);
            write.dstBinding = quint32(b.binding);
            write.descriptorCount = 1;
            if (b.kind == MeshBinding::Kind::Texture) {
                images[i] = { vk<VkSampler>(m_samplers.at(i)), vk<VkImageView>(now.at(i)),
                              VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL };
                write.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
                write.pImageInfo = &images[i];
            } else {
                const bool uniform = b.kind == MeshBinding::Kind::UniformDynamic;
                buffers[i] = { vk<VkBuffer>(now.at(i)), 0, uniform ? VkDeviceSize(b.range) : VK_WHOLE_SIZE };
                write.descriptorType = uniform ? VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC : VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
                write.pBufferInfo = &buffers[i];
            }
            writes.append(write);
        }
        m_made.functions->vkUpdateDescriptorSets(deviceOf(m_made.device), quint32(writes.size()), writes.constData(), 0,
                                                 nullptr);
        slot.holds = QList<quint64>(now.cbegin(), now.cend());
        slot.objects = objects;
    }
    cb->beginExternal();
    const auto *native = static_cast<const QRhiVulkanCommandBufferNativeHandles *>(cb->nativeHandles());
    if (!native || !native->commandBuffer) {
        cb->endExternal();
        *error = QStringLiteral("found no native command buffer");
        return false;
    }
    const VkCommandBuffer vcb = native->commandBuffer;
    QVulkanDeviceFunctions *const functions = m_made.functions;
    functions->vkCmdBindPipeline(vcb, VK_PIPELINE_BIND_POINT_GRAPHICS, vk<VkPipeline>(m_pipeline));
    if (slot.set) {
        const VkDescriptorSet set = vk<VkDescriptorSet>(slot.set);
        functions->vkCmdBindDescriptorSets(vcb, VK_PIPELINE_BIND_POINT_GRAPHICS, vk<VkPipelineLayout>(m_made.layout), 0,
                                           1, &set, quint32(offsets.size()), offsets.constData());
    }
    // QRhi's rectangles count rows from the bottom, Vulkan's from the top.
    const VkViewport view = { float(viewport.x()), float(target.height() - viewport.y() - viewport.height()),
                              float(viewport.width()), float(viewport.height()), 0.0f, 1.0f };
    const VkRect2D cut = { { scissor.x(), target.height() - scissor.y() - scissor.height() },
                           { quint32(scissor.width()), quint32(scissor.height()) } };
    functions->vkCmdSetViewport(vcb, 0, 1, &view);
    functions->vkCmdSetScissor(vcb, 0, 1, &cut);
    const GpuUnitBrackets *const timed = gpuUnitBrackets(); // null unless the record's units are timed
    const int counted = timed ? timed->beginDraw(timed->owner, vcb) : -1;
    reinterpret_cast<PFN_vkCmdDrawMeshTasksEXT>(m_drawMeshTasks)(vcb, groups[0], groups[1], groups[2]);
    if (counted >= 0)
        timed->endDraw(timed->owner, vcb, counted);
    cb->endExternal();
    countWork(FrameWork::MeshDraws);
    g_draws.fetchAndAddRelaxed(1);
    g_groups.fetchAndAddRelaxed(qint64(groups[0]) * groups[1] * groups[2]);
    return true;
}

void MeshShaderPass::addReads(const QList<MeshValue> &values, QList<MeshRead> *reads) const
{
    const PipelineRecipe &recipe = m_state.recipe;
    for (qsizetype i = 0; i < qMin(values.size(), recipe.bindings.size()); ++i) {
        const MeshValue &value = values.at(i);
        if (!value.texture && !value.buffer)
            continue;                         // draw() says so
        const quint32 by = recipe.bindings.at(i).stages;
        const quint32 stages = (by & VK_SHADER_STAGE_FRAGMENT_BIT ? quint32(VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT) : 0u)
            | (by & VK_SHADER_STAGE_MESH_BIT_EXT ? quint32(VK_PIPELINE_STAGE_MESH_SHADER_BIT_EXT) : 0u)
            | (by & VK_SHADER_STAGE_TASK_BIT_EXT ? quint32(VK_PIPELINE_STAGE_TASK_SHADER_BIT_EXT) : 0u);
        const auto same = std::find_if(reads->begin(), reads->end(), [&value](const MeshRead &read) {
            return read.texture == value.texture && read.buffer == value.buffer;
        });
        if (same != reads->end())
            same->stages |= stages;
        else
            reads->append(MeshRead { value.texture, value.buffer, stages });
    }
}

const quint32 kDrawStages = VK_PIPELINE_STAGE_VERTEX_SHADER_BIT | VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT;

void makeMeshReadsReady(QRhi *rhi, QRhiCommandBuffer *cb, const QList<MeshRead> &reads)
{
    const QRhiVulkanNativeHandles *handles = handlesOf(rhi);
    QVulkanDeviceFunctions *functions = handles ? handles->inst->deviceFunctions(handles->dev) : nullptr;
    if (!functions)
        return;
    constexpr VkImageLayout kRead = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
    QVarLengthArray<VkImageMemoryBarrier, 24> images;
    QVarLengthArray<VkBufferMemoryBarrier, 24> buffers;
    VkPipelineStageFlags readers = 0;
    // Whether the last use left it read by all of `stages`; else what a barrier will have made it.
    const auto readable = [&readers](VkAccessFlags &access, VkPipelineStageFlags &stage, quint32 stages, bool layout) {
        const bool read = layout && access == VK_ACCESS_SHADER_READ_BIT;
        if (read && (stage & stages) == stages)
            return true;
        stage = (read ? stage : 0) | stages;  // who read it before still may: the next write waits for them all
        access = VK_ACCESS_SHADER_READ_BIT;
        readers |= stages;
        return false;
    };
    for (const MeshRead &read : reads) {
        if (read.texture) {
            auto *texture = static_cast<QVkTexture *>(read.texture);
            texture->lastActiveFrameSlot = rhi->currentFrameSlot();
            const VkImageLayout from = texture->usageState.layout;
            if (readable(texture->usageState.access, texture->usageState.stage, read.stages, from == kRead))
                continue;
            texture->usageState.layout = kRead;
            VkImageMemoryBarrier barrier = {};
            barrier.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER;
            barrier.srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT;
            barrier.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
            barrier.oldLayout = from;
            barrier.newLayout = kRead;
            barrier.srcQueueFamilyIndex = barrier.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
            barrier.image = texture->image;
            barrier.subresourceRange.aspectMask = aspectOf(texture);
            barrier.subresourceRange.levelCount = VK_REMAINING_MIP_LEVELS;
            barrier.subresourceRange.layerCount = VK_REMAINING_ARRAY_LAYERS;
            images.append(barrier);
        } else if (read.buffer) {
            auto *buffer = static_cast<QVkBuffer *>(read.buffer);
            buffer->lastActiveFrameSlot = rhi->currentFrameSlot();
            if (buffer->type() == QRhiBuffer::Dynamic)
                continue;                     // the host writes it, and the frame's submission shows it to every stage
            if (readable(buffer->usageState[0].access, buffer->usageState[0].stage, read.stages, true))
                continue;
            VkBufferMemoryBarrier barrier = {};
            barrier.sType = VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER;
            barrier.srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT;
            barrier.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
            barrier.srcQueueFamilyIndex = barrier.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
            barrier.buffer = buffer->buffers[0];
            barrier.size = VK_WHOLE_SIZE;
            buffers.append(barrier);
        }
    }
    if ((images.isEmpty() && buffers.isEmpty()) || g_skipReadsReady.loadRelaxed() != 0)
        return;
    cb->beginExternal();
    const auto *native = static_cast<const QRhiVulkanCommandBufferNativeHandles *>(cb->nativeHandles());
    if (native && native->commandBuffer) {
        // From every earlier command, as the core's other barriers: a texture it moved itself has QRhi's old stage.
        pipelineBarrierCounted(functions, native->commandBuffer, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, readers, 0, 0,
                               nullptr, quint32(buffers.size()), buffers.constData(), quint32(images.size()),
                               images.constData());
    }
    cb->endExternal();
}

void setSkipMeshReadsReady(bool skip)
{
    g_skipReadsReady.storeRelaxed(skip ? 1 : 0);
}

void noteMeshReads(const QList<MeshRead> &reads)
{
    // A barrier's first scope takes the stages before the named one with it, so a texture noted as read by the fragment
    // stage covers the mesh stages; one noted as read by a vertex stage does not.
    const auto note = [](VkAccessFlags access, VkPipelineStageFlags &stage, quint32 stages) {
        if (access == VK_ACCESS_SHADER_READ_BIT && !(stage & VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT))
            stage |= stages;
    };
    for (const MeshRead &read : reads) {
        if (read.texture) {
            auto &state = static_cast<QVkTexture *>(read.texture)->usageState;
            note(state.access, state.stage, read.stages);
        } else if (read.buffer && read.buffer->type() != QRhiBuffer::Dynamic) {
            auto &state = static_cast<QVkBuffer *>(read.buffer)->usageState[0];
            note(state.access, state.stage, read.stages);
        }
    }
}

} // namespace srpss_core
