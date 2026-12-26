#include "mesh_shader_pass.h"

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

VkBlendFactor blendFactor(QRhiGraphicsPipeline::BlendFactor f)
{
    switch (f) {
    case QRhiGraphicsPipeline::Zero: return VK_BLEND_FACTOR_ZERO;
    case QRhiGraphicsPipeline::One: return VK_BLEND_FACTOR_ONE;
    case QRhiGraphicsPipeline::SrcColor: return VK_BLEND_FACTOR_SRC_COLOR;
    case QRhiGraphicsPipeline::OneMinusSrcColor: return VK_BLEND_FACTOR_ONE_MINUS_SRC_COLOR;
    case QRhiGraphicsPipeline::DstColor: return VK_BLEND_FACTOR_DST_COLOR;
    case QRhiGraphicsPipeline::OneMinusDstColor: return VK_BLEND_FACTOR_ONE_MINUS_DST_COLOR;
    case QRhiGraphicsPipeline::SrcAlpha: return VK_BLEND_FACTOR_SRC_ALPHA;
    case QRhiGraphicsPipeline::OneMinusSrcAlpha: return VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA;
    case QRhiGraphicsPipeline::DstAlpha: return VK_BLEND_FACTOR_DST_ALPHA;
    case QRhiGraphicsPipeline::OneMinusDstAlpha: return VK_BLEND_FACTOR_ONE_MINUS_DST_ALPHA;
    case QRhiGraphicsPipeline::SrcAlphaSaturate: return VK_BLEND_FACTOR_SRC_ALPHA_SATURATE;
    default: return VK_BLEND_FACTOR_MAX_ENUM; // a constant or a second source: no pass declares one
    }
}

VkBlendOp blendOp(QRhiGraphicsPipeline::BlendOp op)
{
    switch (op) {
    case QRhiGraphicsPipeline::Subtract: return VK_BLEND_OP_SUBTRACT;
    case QRhiGraphicsPipeline::ReverseSubtract: return VK_BLEND_OP_REVERSE_SUBTRACT;
    case QRhiGraphicsPipeline::Min: return VK_BLEND_OP_MIN;
    case QRhiGraphicsPipeline::Max: return VK_BLEND_OP_MAX;
    default: return VK_BLEND_OP_ADD;
    }
}

VkCompareOp compareOp(int op) // QRhi's pipeline and sampler comparisons are listed in the same order
{
    static const VkCompareOp ops[] = { VK_COMPARE_OP_NEVER, VK_COMPARE_OP_LESS, VK_COMPARE_OP_EQUAL,
                                       VK_COMPARE_OP_LESS_OR_EQUAL, VK_COMPARE_OP_GREATER, VK_COMPARE_OP_NOT_EQUAL,
                                       VK_COMPARE_OP_GREATER_OR_EQUAL, VK_COMPARE_OP_ALWAYS };
    return op >= 0 && op < 8 ? ops[op] : VK_COMPARE_OP_ALWAYS;
}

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
    if (!handle || !m_functions || !m_device)
        return;
    RawVulkanObject object;
    object.device = m_device;
    object.functions = m_functions;
    object.kind = RawVulkanKind(kind);
    object.handle = handle;
    deferRawVulkanDestroy(object, edge);
}

void MeshShaderPass::release(qint64 edge)
{
    retire(int(RawVulkanKind::Pipeline), m_pipeline, edge);
    retire(int(RawVulkanKind::PipelineLayout), m_layout, edge);
    retire(int(RawVulkanKind::DescriptorPool), m_pool, edge); // its sets go with it
    retire(int(RawVulkanKind::DescriptorSetLayout), m_setLayout, edge);
    for (const View &view : m_views)
        retire(int(RawVulkanKind::ImageView), view.view, edge);
    for (const quint64 sampler : m_samplers)
        retire(int(RawVulkanKind::Sampler), sampler, edge);
    m_pipeline = m_layout = m_pool = m_setLayout = 0;
    m_views.clear();
    m_samplers.clear();
    m_slots.clear();
}

bool MeshShaderPass::prepare(QRhi *rhi, const MeshPipelineState &state, QString *error)
{
    release(0);
    const QRhiVulkanNativeHandles *handles = handlesOf(rhi);
    if (!meshShadersAvailable(rhi, error))
        return false;
    m_state = state;
    m_device = raw(handles->dev);
    m_functions = handles->inst->deviceFunctions(handles->dev);
    const auto deviceProc = reinterpret_cast<PFN_vkGetDeviceProcAddr>(handles->inst->getInstanceProcAddr("vkGetDeviceProcAddr"));
    m_drawMeshTasks = deviceProc ? reinterpret_cast<void *>(deviceProc(handles->dev, "vkCmdDrawMeshTasksEXT")) : nullptr;
    if (!m_functions || !m_drawMeshTasks) {
        *error = QStringLiteral("the device's mesh draw command does not resolve");
        return false;
    }
    // What the stages ask against what the device gives, before any pipeline exists.
    const QJsonObject limits = meshFacts(rhi).value(QLatin1String("limits")).toObject();
    const auto limit = [&limits](const char *name) { return quint64(limits.value(QLatin1String(name)).toDouble()); };
    const auto over = [error](const char *what, quint64 asked, quint64 held) {
        if (asked <= held)
            return false;
        *error = QStringLiteral("its %1 is %2 and the device's limit %3").arg(QLatin1String(what)).arg(asked).arg(held);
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
    if (stageOver(m_state.meshInfo, "mesh") || (!m_state.task.isEmpty() && stageOver(m_state.taskInfo, "task"))
        || over("mesh's vertices", m_state.meshInfo.maxVertices, limit("max_mesh_output_vertices"))
        || over("mesh's triangles", m_state.meshInfo.maxPrimitives, limit("max_mesh_output_primitives")))
        return false;
    const QString first = m_state.task.isEmpty() ? QStringLiteral("mesh") : QStringLiteral("task");
    const QJsonArray groups = limits.value(QStringLiteral("max_%1_work_group_count").arg(first)).toArray();
    for (int a = 0; a < 3; ++a)
        m_maxGroups[a] = quint64(groups.at(a).toDouble());
    m_maxGroupsTotal = quint64(limits.value(QStringLiteral("max_%1_work_group_total_count").arg(first)).toDouble());

    // The set: one layout, one set a frame slot, written when what it names changes. Dynamic offsets go in the order of
    // their bindings, so the bindings stand in it.
    std::sort(m_state.bindings.begin(), m_state.bindings.end(),
              [](const MeshBinding &a, const MeshBinding &b) { return a.binding < b.binding; });
    const VkDevice device = deviceOf(m_device);
    const int slotCount = qMax(1, rhi->resourceLimit(QRhi::FramesInFlight));
    QVarLengthArray<VkDescriptorSetLayoutBinding, 24> entries;
    quint32 perKind[3] = {};
    for (const MeshBinding &b : std::as_const(m_state.bindings)) {
        VkDescriptorSetLayoutBinding entry = {};
        entry.binding = quint32(b.binding);
        entry.descriptorCount = 1;
        entry.descriptorType = b.kind == MeshBinding::Kind::UniformDynamic ? VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC
            : b.kind == MeshBinding::Kind::Storage                        ? VK_DESCRIPTOR_TYPE_STORAGE_BUFFER
                                                                          : VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
        entry.stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
        if (b.kind != MeshBinding::Kind::Texture)
            entry.stageFlags |= VK_SHADER_STAGE_MESH_BIT_EXT | (m_state.task.isEmpty() ? 0 : VK_SHADER_STAGE_TASK_BIT_EXT);
        entries.append(entry);
        ++perKind[int(b.kind)];
    }
    const auto failed = [this, error](VkResult result, const char *what) {
        if (result == VK_SUCCESS)
            return false;
        *error = QStringLiteral("its %1 could not be made (VkResult %2)").arg(QLatin1String(what)).arg(int(result));
        release(0);
        return true;
    };
    VkDescriptorSetLayoutCreateInfo setInfo = {};
    setInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
    setInfo.bindingCount = quint32(entries.size());
    setInfo.pBindings = entries.constData();
    VkDescriptorSetLayout setLayout = VK_NULL_HANDLE;
    if (failed(m_functions->vkCreateDescriptorSetLayout(device, &setInfo, nullptr, &setLayout), "set layout"))
        return false;
    m_setLayout = raw(setLayout);
    VkPipelineLayoutCreateInfo layoutInfo = {};
    layoutInfo.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO;
    layoutInfo.setLayoutCount = 1;
    layoutInfo.pSetLayouts = &setLayout;
    VkPipelineLayout layout = VK_NULL_HANDLE;
    if (failed(m_functions->vkCreatePipelineLayout(device, &layoutInfo, nullptr, &layout), "pipeline layout"))
        return false;
    m_layout = raw(layout);
    QVarLengthArray<VkDescriptorPoolSize, 3> sizes;
    const VkDescriptorType types[3] = { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
                                        VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER };
    for (int k = 0; k < 3; ++k) {
        if (perKind[k])
            sizes.append({ types[k], perKind[k] * quint32(slotCount) });
    }
    m_slots.resize(slotCount);
    if (!entries.isEmpty()) {
        VkDescriptorPoolCreateInfo poolInfo = {};
        poolInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO;
        poolInfo.maxSets = quint32(slotCount);
        poolInfo.poolSizeCount = quint32(sizes.size());
        poolInfo.pPoolSizes = sizes.constData();
        VkDescriptorPool pool = VK_NULL_HANDLE;
        if (failed(m_functions->vkCreateDescriptorPool(device, &poolInfo, nullptr, &pool), "descriptor pool"))
            return false;
        m_pool = raw(pool);
        for (Slot &slot : m_slots) {
            VkDescriptorSetAllocateInfo allocate = {};
            allocate.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO;
            allocate.descriptorPool = pool;
            allocate.descriptorSetCount = 1;
            allocate.pSetLayouts = &setLayout;
            VkDescriptorSet set = VK_NULL_HANDLE;
            if (failed(m_functions->vkAllocateDescriptorSets(device, &allocate, &set), "descriptor set"))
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
        info.compareOp = compareOp(int(b.compare));
        info.maxLod = b.mipFilter == QRhiSampler::None ? 0.25f : 1000.0f; // QRhi's own
        VkSampler sampler = VK_NULL_HANDLE;
        if (failed(m_functions->vkCreateSampler(device, &info, nullptr, &sampler), "sampler"))
            return false;
        m_samplers[i] = raw(sampler);
    }
    return true;
}

bool MeshShaderPass::create()
{
    m_failure.clear();
    if (!m_layout || !m_state.renderPass) {
        m_failure = QStringLiteral("nothing was prepared");
        return false;
    }
    const auto *renderPass = static_cast<const QRhiVulkanRenderPassNativeHandles *>(m_state.renderPass->nativeHandles());
    if (!renderPass || !renderPass->renderPass) {
        m_failure = QStringLiteral("its target has no Vulkan render pass");
        return false;
    }
    const VkDevice device = deviceOf(m_device);
    VkShaderModule modules[3] = {};
    QVarLengthArray<VkPipelineShaderStageCreateInfo, 3> stages;
    VkResult result = VK_SUCCESS;
    const auto stage = [&](const QByteArray &spirv, VkShaderStageFlagBits flag) {
        QList<quint32> code(spirv.size() / 4);
        std::memcpy(code.data(), spirv.constData(), size_t(code.size()) * 4);
        VkShaderModuleCreateInfo info = {};
        info.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO;
        info.codeSize = size_t(code.size()) * 4;
        info.pCode = code.constData();
        VkShaderModule module = VK_NULL_HANDLE;
        if (result == VK_SUCCESS)
            result = m_functions->vkCreateShaderModule(device, &info, nullptr, &module);
        modules[stages.size()] = module;
        VkPipelineShaderStageCreateInfo s = {};
        s.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        s.stage = flag;
        s.module = module;
        s.pName = "main";
        stages.append(s);
    };
    if (!m_state.task.isEmpty())
        stage(m_state.task, VK_SHADER_STAGE_TASK_BIT_EXT);
    stage(m_state.mesh, VK_SHADER_STAGE_MESH_BIT_EXT);
    stage(m_state.fragment, VK_SHADER_STAGE_FRAGMENT_BIT);

    VkPipelineViewportStateCreateInfo viewport = {};
    viewport.sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO;
    viewport.viewportCount = viewport.scissorCount = 1;
    const VkDynamicState dynamicStates[] = { VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR };
    VkPipelineDynamicStateCreateInfo dynamic = {};
    dynamic.sType = VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO;
    dynamic.dynamicStateCount = 2;
    dynamic.pDynamicStates = dynamicStates;
    VkPipelineRasterizationStateCreateInfo raster = {};
    raster.sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO;
    raster.polygonMode = VK_POLYGON_MODE_FILL;
    raster.cullMode = m_state.cull == QRhiGraphicsPipeline::Back    ? VK_CULL_MODE_BACK_BIT
                      : m_state.cull == QRhiGraphicsPipeline::Front ? VK_CULL_MODE_FRONT_BIT
                                                                    : VK_CULL_MODE_NONE;
    raster.frontFace = m_state.front == QRhiGraphicsPipeline::CCW ? VK_FRONT_FACE_COUNTER_CLOCKWISE : VK_FRONT_FACE_CLOCKWISE;
    raster.depthBiasEnable = m_state.depthBias != 0 || m_state.depthSlopeBias != 0.0f;
    raster.depthBiasConstantFactor = float(m_state.depthBias);
    raster.depthBiasSlopeFactor = m_state.depthSlopeBias;
    raster.lineWidth = 1.0f;
    VkPipelineMultisampleStateCreateInfo multisample = {};
    multisample.sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO;
    multisample.rasterizationSamples = VkSampleCountFlagBits(qMax(1, m_state.samples));
    VkPipelineDepthStencilStateCreateInfo depth = {};
    depth.sType = VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO;
    depth.depthTestEnable = m_state.depthTest;
    depth.depthWriteEnable = m_state.depthWrite;
    depth.depthCompareOp = compareOp(int(m_state.depthOp));
    QVarLengthArray<VkPipelineColorBlendAttachmentState, 4> blends;
    bool blendsKnown = true;
    for (const QRhiGraphicsPipeline::TargetBlend &b : std::as_const(m_state.blends)) {
        VkPipelineColorBlendAttachmentState a = {};
        a.blendEnable = b.enable;
        a.srcColorBlendFactor = blendFactor(b.srcColor);
        a.dstColorBlendFactor = blendFactor(b.dstColor);
        a.colorBlendOp = blendOp(b.opColor);
        a.srcAlphaBlendFactor = blendFactor(b.srcAlpha);
        a.dstAlphaBlendFactor = blendFactor(b.dstAlpha);
        a.alphaBlendOp = blendOp(b.opAlpha);
        a.colorWriteMask = VkColorComponentFlags(b.colorWrite.toInt());
        blendsKnown = blendsKnown && a.srcColorBlendFactor != VK_BLEND_FACTOR_MAX_ENUM
            && a.dstColorBlendFactor != VK_BLEND_FACTOR_MAX_ENUM && a.srcAlphaBlendFactor != VK_BLEND_FACTOR_MAX_ENUM
            && a.dstAlphaBlendFactor != VK_BLEND_FACTOR_MAX_ENUM;
        blends.append(a);
    }
    VkPipelineColorBlendStateCreateInfo blend = {};
    blend.sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO;
    blend.attachmentCount = quint32(blends.size());
    blend.pAttachments = blends.constData();
    VkGraphicsPipelineCreateInfo info = {};
    info.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO;
    info.stageCount = quint32(stages.size());
    info.pStages = stages.constData();
    info.pViewportState = &viewport;
    info.pRasterizationState = &raster;
    info.pMultisampleState = &multisample;
    info.pDepthStencilState = &depth;
    info.pColorBlendState = &blend;
    info.pDynamicState = &dynamic;
    info.layout = vk<VkPipelineLayout>(m_layout);
    info.renderPass = renderPass->renderPass;
    VkPipeline pipeline = VK_NULL_HANDLE;
    if (result == VK_SUCCESS && blendsKnown)
        result = m_functions->vkCreateGraphicsPipelines(device, VK_NULL_HANDLE, 1, &info, nullptr, &pipeline);
    for (const VkShaderModule module : modules) {
        if (module)
            m_functions->vkDestroyShaderModule(device, module, nullptr); // a made pipeline needs them no more
    }
    if (result != VK_SUCCESS || !pipeline) {
        m_failure = blendsKnown ? QStringLiteral("VkResult %1").arg(int(result))
                                : QStringLiteral("a blend factor no pass declares");
        return false;
    }
    m_pipeline = raw(pipeline);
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
        : m_functions->vkCreateImageView(deviceOf(m_device), &info, nullptr, &made);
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
        m_functions->vkUpdateDescriptorSets(deviceOf(m_device), quint32(writes.size()), writes.constData(), 0, nullptr);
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
    m_functions->vkCmdBindPipeline(vcb, VK_PIPELINE_BIND_POINT_GRAPHICS, vk<VkPipeline>(m_pipeline));
    if (slot.set) {
        const VkDescriptorSet set = vk<VkDescriptorSet>(slot.set);
        m_functions->vkCmdBindDescriptorSets(vcb, VK_PIPELINE_BIND_POINT_GRAPHICS, vk<VkPipelineLayout>(m_layout), 0, 1,
                                             &set, quint32(offsets.size()), offsets.constData());
    }
    // QRhi's rectangles count rows from the bottom, Vulkan's from the top.
    const VkViewport view = { float(viewport.x()), float(target.height() - viewport.y() - viewport.height()),
                              float(viewport.width()), float(viewport.height()), 0.0f, 1.0f };
    const VkRect2D cut = { { scissor.x(), target.height() - scissor.y() - scissor.height() },
                           { quint32(scissor.width()), quint32(scissor.height()) } };
    m_functions->vkCmdSetViewport(vcb, 0, 1, &view);
    m_functions->vkCmdSetScissor(vcb, 0, 1, &cut);
    reinterpret_cast<PFN_vkCmdDrawMeshTasksEXT>(m_drawMeshTasks)(vcb, groups[0], groups[1], groups[2]);
    cb->endExternal();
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
        functions->vkCmdPipelineBarrier(native->commandBuffer,
                                        VK_PIPELINE_STAGE_TRANSFER_BIT | VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                                        VK_PIPELINE_STAGE_MESH_SHADER_BIT_EXT
                                            | (task ? VK_PIPELINE_STAGE_TASK_SHADER_BIT_EXT : 0),
                                        0, 1, &barrier, 0, nullptr, 0, nullptr);
    }
    cb->endExternal();
    return native && native->commandBuffer;
}

} // namespace srpss_core
