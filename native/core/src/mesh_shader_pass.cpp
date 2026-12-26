#include "mesh_shader_pass.h"

#include "frame_work.h"
#include "pipeline_door.h"
#include "vulkan_context.h"

#include <rhi/qrhi_platform.h>

#include <QtCore/QAtomicInteger>
#include <QtCore/QHash>
#include <QtCore/QJsonArray>
#include <QtCore/QVarLengthArray>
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

} // namespace

QJsonObject MeshStageInfo::toJson() const
{
    return { { QStringLiteral("local_size"), QJsonArray { double(localSize[0]), double(localSize[1]), double(localSize[2]) } },
             { QStringLiteral("max_vertices"), double(maxVertices) },
             { QStringLiteral("max_primitives"), double(maxPrimitives) },
             { QStringLiteral("uniforms"), numbers(uniforms) },
             { QStringLiteral("storage"), numbers(storage) },
             { QStringLiteral("outputs"), numbers(outputs) } };
}

bool readMeshStage(const QByteArray &spirv, bool task, MeshStageInfo *out, QString *error)
{
    // SPIR-V: five header words, then instructions (their word count in the high half of the first word).
    constexpr quint32 kMagic = 0x07230203u;
    constexpr quint32 kTaskModel = 5364, kMeshModel = 5365;
    const qsizetype words = spirv.size() / 4;
    const QString what = task ? QStringLiteral("task stage") : QStringLiteral("mesh stage");
    if (spirv.size() % 4 != 0 || words < 6) {
        *error = QStringLiteral("its %1 is no SPIR-V").arg(what);
        return false;
    }
    QList<quint32> code(words);
    std::memcpy(code.data(), spirv.constData(), size_t(spirv.size()));
    if (code.at(0) != kMagic) {
        *error = QStringLiteral("its %1 is no SPIR-V").arg(what);
        return false;
    }
    struct Decorated { int binding = -1; int set = 0; int location = -1; bool builtin = false; };
    QHash<quint32, Decorated> decorated;
    struct Variable { quint32 id; quint32 storage; };
    QList<Variable> variables;
    MeshStageInfo info;
    info.task = task;
    int entries = 0;
    bool model = false, triangles = false, sized = false;
    for (qsizetype at = 5; at < words;) {
        const quint32 count = code.at(at) >> 16;
        const quint32 op = code.at(at) & 0xffffu;
        if (count == 0 || at + qsizetype(count) > words) {
            *error = QStringLiteral("its %1's SPIR-V is cut short").arg(what);
            return false;
        }
        const quint32 *word = code.constData() + at;
        if (op == 15 && count >= 4) {                                // OpEntryPoint
            ++entries;
            model = word[1] == (task ? kTaskModel : kMeshModel);
            if (std::strncmp(reinterpret_cast<const char *>(word + 3), "main", size_t(count - 3) * 4) != 0)
                model = false;
        } else if (op == 16 && count >= 3) {                         // OpExecutionMode
            if (word[2] == 17 && count >= 6) {                       // LocalSize
                std::memcpy(info.localSize, word + 3, sizeof(info.localSize));
                sized = true;
            } else if (word[2] == 26 && count >= 4) {                // OutputVertices
                info.maxVertices = word[3];
            } else if (word[2] == 5270 && count >= 4) {              // OutputPrimitivesEXT
                info.maxPrimitives = word[3];
            } else if (word[2] == 5298) {                            // OutputTrianglesEXT
                triangles = true;
            }
        } else if (op == 71 && count >= 3) {                         // OpDecorate
            Decorated &d = decorated[word[1]];
            if (word[2] == 11)
                d.builtin = true;
            else if (count >= 4 && word[2] == 30)
                d.location = int(word[3]);
            else if (count >= 4 && word[2] == 33)
                d.binding = int(word[3]);
            else if (count >= 4 && word[2] == 34)
                d.set = int(word[3]);
        } else if (op == 59 && count >= 4) {                         // OpVariable
            variables.append({ word[2], word[3] });
        }
        at += count;
    }
    if (entries != 1 || !model || !sized) {
        *error = QStringLiteral("its %1 is not one %1 named main with a fixed workgroup size").arg(what);
        return false;
    }
    if (!task && (!triangles || info.maxVertices == 0 || info.maxPrimitives == 0)) {
        *error = QStringLiteral("its mesh stage does not put out triangles");
        return false;
    }
    for (const Variable &v : variables) {
        const Decorated d = decorated.value(v.id);
        const bool resource = v.storage == 0 || v.storage == 2 || v.storage == 12; // UniformConstant, Uniform, StorageBuffer
        if (v.storage == 9 || v.storage == 0 || (resource && (d.set != 0 || d.binding < 0))) {
            *error = QStringLiteral("its %1 reads a texture, a push constant or a resource of no binding in set 0: it "
                                    "reads the pass's uniform blocks and storage only").arg(what);
            return false;
        }
        if (v.storage == 2)
            info.uniforms.append(d.binding);
        else if (v.storage == 12)
            info.storage.append(d.binding);
        else if (v.storage == 3 && !task && d.location >= 0)
            info.outputs.append(d.location);
    }
    info.valid = true;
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
    // their bindings, so the bindings stand in it.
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
        entry.stages = quint32(QRhiShaderResourceBinding::FragmentStage);
        if (b.kind != MeshBinding::Kind::Texture)
            entry.stages |= 1u << kMeshStage | (hasTask() ? 1u << kTaskStage : 0u);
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
    info.subresourceRange.aspectMask = texture->format() == QRhiTexture::D32F ? VK_IMAGE_ASPECT_DEPTH_BIT
                                                                              : VK_IMAGE_ASPECT_COLOR_BIT;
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
    reinterpret_cast<PFN_vkCmdDrawMeshTasksEXT>(m_drawMeshTasks)(vcb, groups[0], groups[1], groups[2]);
    cb->endExternal();
    countWork(FrameWork::MeshDraws);
    g_draws.fetchAndAddRelaxed(1);
    g_groups.fetchAndAddRelaxed(qint64(groups[0]) * groups[1] * groups[2]);
    return true;
}

bool MeshShaderPass::recordStorageBarrier(QRhi *rhi, QRhiCommandBuffer *cb, bool task)
{
    const QRhiVulkanNativeHandles *handles = handlesOf(rhi);
    QVulkanDeviceFunctions *functions = handles ? handles->inst->deviceFunctions(handles->dev) : nullptr;
    if (!functions)
        return false;
    cb->beginExternal();
    const auto *native = static_cast<const QRhiVulkanCommandBufferNativeHandles *>(cb->nativeHandles());
    if (native && native->commandBuffer) {
        VkMemoryBarrier barrier = {};
        barrier.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER;
        barrier.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT | VK_ACCESS_SHADER_WRITE_BIT;
        barrier.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
        pipelineBarrierCounted(functions, native->commandBuffer,
                               VK_PIPELINE_STAGE_TRANSFER_BIT | VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                               VK_PIPELINE_STAGE_MESH_SHADER_BIT_EXT
                                   | (task ? VK_PIPELINE_STAGE_TASK_SHADER_BIT_EXT : 0),
                               0, 1, &barrier, 0, nullptr, 0, nullptr);
    }
    cb->endExternal();
    return native && native->commandBuffer;
}

} // namespace srpss_core
