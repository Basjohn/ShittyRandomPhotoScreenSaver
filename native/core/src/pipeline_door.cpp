#include "pipeline_door.h"

#include "core_shader_files.h"
#include "mesh_shader_pass.h"
#include "rhi_owned.h"

#include <rhi/qrhi_platform.h>

#include <QtCore/QAtomicInteger>
#include <QtCore/QElapsedTimer>
#include <QtCore/QHash>
#include <QtCore/QMutex>
#include <QtCore/QSet>
#include <QtCore/QVarLengthArray>
#include <QtCore/QtGlobal>
#include <QtGui/QVulkanFunctions>
#include <QtGui/QVulkanInstance>

#include <cstring>
#include <memory>
#include <utility>

#include <vulkan/vulkan.h>

namespace srpss_core {

namespace {

struct Tally
{
    qint64 made = 0;
    qint64 failed = 0;
    qint64 longOnes = 0;
    double ms = 0.0;
    double longest = 0.0;
};

struct Held
{
    QByteArray key;
    const void *user = nullptr;
};

struct Door
{
    QMutex mutex;
    QSet<QByteArray> known[kPipelineAskers];
    QHash<QByteArray, QSet<QByteArray>> usesTold; // by label
    PipelineNotes waiting;
    Tally tallies[kPipelineAskers];
    QHash<const void *, Held> held;
    QHash<QString, int> without;             // made without a recipe, by the reason
};

Door &door()
{
    static Door &one = *new Door;            // a module global outlives the process's teardown
    return one;
}

QAtomicInteger<int> g_inFlight { 0 };
QAtomicInteger<quint32> g_salt { 0 };
thread_local const PipelineScope *t_scope = nullptr;

// Under the door's lock.
void tellUse(Door &d, const QByteArray &label, const QByteArray &key)
{
    if (label.isEmpty() || key.isEmpty())
        return;
    QSet<QByteArray> &told = d.usesTold[label];
    if (told.contains(key))
        return;
    told.insert(key);
    d.waiting.uses.append(PipelineUse { label, key });
}

void note(const PipelineRecipe &recipe, const void *pipeline, bool made, double ms)
{
    const PipelineScope *const scope = t_scope;
    const PipelineAsker asker = scope ? scope->asker : PipelineAsker::Window;
    const QByteArray bytes = made ? recipeBytes(recipe) : QByteArray();
    const QByteArray key = recipeKey(bytes);
    Door &d = door();
    QMutexLocker lock(&d.mutex);
    Tally &tally = d.tallies[int(asker)];
    ++(made ? tally.made : tally.failed);
    tally.ms += ms;
    tally.longest = qMax(tally.longest, ms);
    tally.longOnes += ms > kLongCompileMs ? 1 : 0;
    if (!made)
        return;
    if (key.isEmpty()) {
        ++d.without[recipe.why.isEmpty() ? QStringLiteral("a stage without SPIR-V") : recipe.why];
        return;
    }
    if (!d.known[int(asker)].contains(key)) {
        d.known[int(asker)].insert(key);
        d.waiting.pipelines.append(PipelineNote { key, bytes, asker, ms });
    }
    if (asker == PipelineAsker::Twin || asker == PipelineAsker::List)
        return;                               // made ahead and let go at once: nobody uses it
    d.held.insert(pipeline, Held { key, scope ? scope->user : nullptr });
    if (scope)
        tellUse(d, scope->label, key);
}

// `make` timed as a create in flight, then noted.
template <typename Make>
bool passThrough(const PipelineRecipe &recipe, const void *pipeline, Make make)
{
    g_inFlight.fetchAndAddOrdered(1);
    QElapsedTimer timer;
    timer.start();
    const bool made = make();
    const double ms = double(timer.nsecsElapsed()) / 1e6;
    g_inFlight.fetchAndAddOrdered(-1);
    note(recipe, pipeline, made, ms);
    return made;
}

// ----------------------------------------------------------------------------------------------------- the salt

// One SPIR-V module with the salt in it: its generator word, and an OpSourceExtension "srpss-salt-<salt>" before the
// first instruction past the module's head. Neither changes what it computes; a driver keys the whole module (measured
// 9 Dec: 3.8 s cold, 22 ms known). As it was when it does not read as SPIR-V.
QByteArray salted(const QByteArray &spirv, quint32 salt)
{
    constexpr quint32 kSourceContinued = 2, kSource = 3, kSourceExtension = 4, kString = 7, kExtension = 10,
                      kExtInstImport = 11, kMemoryModel = 14, kEntryPoint = 15, kExecutionMode = 16, kCapability = 17,
                      kExecutionModeId = 331;
    if (spirv.size() < 20 || spirv.size() % 4)
        return spirv;
    QList<quint32> words(spirv.size() / 4);
    std::memcpy(words.data(), spirv.constData(), size_t(spirv.size()));
    if (words.at(0) != 0x07230203u)
        return spirv;
    qsizetype at = 5;
    while (at < words.size()) {
        const quint32 count = words.at(at) >> 16;
        const quint32 op = words.at(at) & 0xffffu;
        if (count == 0 || at + qsizetype(count) > words.size())
            return spirv;
        if (op != kCapability && op != kExtension && op != kExtInstImport && op != kMemoryModel && op != kEntryPoint
            && op != kExecutionMode && op != kExecutionModeId && op != kString && op != kSourceExtension
            && op != kSource && op != kSourceContinued)
            break;
        at += count;
    }
    QByteArray text = QByteArrayLiteral("srpss-salt-") + QByteArray::number(salt) + '\0';
    text.append(QByteArray((4 - text.size() % 4) % 4, '\0'));
    QList<quint32> extension(1 + text.size() / 4);
    extension[0] = quint32(extension.size()) << 16 | kSourceExtension;
    std::memcpy(extension.data() + 1, text.constData(), size_t(text.size()));
    words[2] = salt;
    const QList<quint32> out = words.mid(0, at) + extension + words.mid(at);
    return QByteArray(reinterpret_cast<const char *>(out.constData()), out.size() * 4);
}

// Vulkan's own numbers are QRhi's here, so a mesh pipeline's state is cast (mesh_shader_pass.cpp holds the stages').
static_assert(int(QRhiGraphicsPipeline::OneMinusSrc1Alpha) == int(VK_BLEND_FACTOR_ONE_MINUS_SRC1_ALPHA)
              && int(QRhiGraphicsPipeline::SrcAlphaSaturate) == int(VK_BLEND_FACTOR_SRC_ALPHA_SATURATE)
              && int(QRhiGraphicsPipeline::OneMinusSrcAlpha) == int(VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA)
              && int(QRhiGraphicsPipeline::DstColor) == int(VK_BLEND_FACTOR_DST_COLOR));
static_assert(int(QRhiGraphicsPipeline::Add) == int(VK_BLEND_OP_ADD)
              && int(QRhiGraphicsPipeline::ReverseSubtract) == int(VK_BLEND_OP_REVERSE_SUBTRACT)
              && int(QRhiGraphicsPipeline::Max) == int(VK_BLEND_OP_MAX));
static_assert(int(QRhiGraphicsPipeline::Never) == int(VK_COMPARE_OP_NEVER)
              && int(QRhiGraphicsPipeline::LessOrEqual) == int(VK_COMPARE_OP_LESS_OR_EQUAL)
              && int(QRhiGraphicsPipeline::GreaterOrEqual) == int(VK_COMPARE_OP_GREATER_OR_EQUAL)
              && int(QRhiGraphicsPipeline::Always) == int(VK_COMPARE_OP_ALWAYS));
static_assert(int(QRhiGraphicsPipeline::CCW) == int(VK_FRONT_FACE_COUNTER_CLOCKWISE)
              && int(QRhiGraphicsPipeline::Front) == int(VK_CULL_MODE_FRONT_BIT)
              && int(QRhiGraphicsPipeline::Back) == int(VK_CULL_MODE_BACK_BIT));

} // namespace

QRhiShaderStage saltedStage(const QRhiShaderStage &stage, quint32 salt)
{
    QShader shader = stage.shader();
    const QShaderKey key(QShader::SpirvShader, QShaderVersion(100), stage.shaderVariant());
    QShaderCode code = shader.shader(key);
    if (!code.shader().isEmpty()) {
        code.setShader(salted(code.shader(), salt));
        shader.setShader(key, code);
    }
    return QRhiShaderStage(stage.type(), shader, stage.shaderVariant());
}

bool throughTheDoor(const PipelineRecipe &recipe, const void *pipeline, bool (*make)(void *context), void *context)
{
    return passThrough(recipe, pipeline, [&] { return make(context); });
}

const char *pipelineAskerName(PipelineAsker asker)
{
    static const char *const names[kPipelineAskers] = { "window", "job", "twin", "list" };
    return names[int(asker)];
}

PipelineScope::PipelineScope(PipelineAsker who, const QByteArray &what, const void *whose)
    : asker(who), label(what), user(whose), m_outer(t_scope)
{
    t_scope = this;
}

PipelineScope::~PipelineScope()
{
    t_scope = m_outer;
}

QRhiGraphicsPipeline *doorGraphicsPipeline(QRhi *rhi)
{
    return rhi->newGraphicsPipeline();
}

QRhiComputePipeline *doorComputePipeline(QRhi *rhi)
{
    return rhi->newComputePipeline();
}

bool createPipeline(QRhiGraphicsPipeline *pipeline)
{
    const PipelineRecipe recipe = pipelineRecipe(pipeline);
    const auto create = [pipeline] { return pipeline->create(); };
    const quint32 salt = g_salt.loadAcquire();
    if (!salt)
        return passThrough(recipe, pipeline, create);
    const QVarLengthArray<QRhiShaderStage, 4> shipped(pipeline->cbeginShaderStages(), pipeline->cendShaderStages());
    QVarLengthArray<QRhiShaderStage, 4> given;
    for (const QRhiShaderStage &stage : shipped)
        given.append(saltedStage(stage, salt));
    pipeline->setShaderStages(given.cbegin(), given.cend());
    const bool made = passThrough(recipe, pipeline, create);
    pipeline->setShaderStages(shipped.cbegin(), shipped.cend());
    return made;
}

bool createPipeline(QRhiComputePipeline *pipeline)
{
    const PipelineRecipe recipe = pipelineRecipe(pipeline);
    const auto create = [pipeline] { return pipeline->create(); };
    const quint32 salt = g_salt.loadAcquire();
    if (!salt)
        return passThrough(recipe, pipeline, create);
    const QRhiShaderStage shipped = pipeline->shaderStage();
    pipeline->setShaderStage(saltedStage(shipped, salt));
    const bool made = passThrough(recipe, pipeline, create);
    pipeline->setShaderStage(shipped);
    return made;
}

quint64 createMeshPipeline(const PipelineRecipe &recipe, const MeshPipelineLayout &layout,
                           QRhiRenderPassDescriptor *renderPass, const void *owner, QString *why)
{
    const auto *native = static_cast<const QRhiVulkanRenderPassNativeHandles *>(renderPass->nativeHandles());
    if (!native || !native->renderPass) {
        *why = QStringLiteral("its target has no Vulkan render pass");
        return 0;
    }
    QVulkanDeviceFunctions *const functions = layout.functions;
    const VkDevice device = reinterpret_cast<VkDevice>(quintptr(layout.device));
    const quint32 salt = g_salt.loadAcquire();
    QVarLengthArray<VkShaderModule, 3> modules;
    QVarLengthArray<VkPipelineShaderStageCreateInfo, 3> stages;
    VkResult result = VK_SUCCESS;
    for (const RecipeStage &stage : recipe.stages) {
        const QByteArray spirv = salt ? salted(stage.spirv, salt) : stage.spirv;
        QList<quint32> code(spirv.size() / 4);
        std::memcpy(code.data(), spirv.constData(), size_t(code.size()) * 4);
        VkShaderModuleCreateInfo info = {};
        info.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO;
        info.codeSize = size_t(code.size()) * 4;
        info.pCode = code.constData();
        VkShaderModule module = VK_NULL_HANDLE;
        result = functions->vkCreateShaderModule(device, &info, nullptr, &module);
        if (result != VK_SUCCESS)
            break;
        modules.append(module);
        VkPipelineShaderStageCreateInfo s = {};
        s.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        s.stage = VkShaderStageFlagBits(1 << stage.type);
        s.module = module;
        s.pName = "main";
        stages.append(s);
    }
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
    raster.cullMode = VkCullModeFlags(int(recipe.cullMode));
    raster.frontFace = VkFrontFace(int(recipe.frontFace));
    raster.depthBiasEnable = recipe.depthBias != 0 || recipe.slopeScaledDepthBias != 0.0f;
    raster.depthBiasConstantFactor = float(recipe.depthBias);
    raster.depthBiasSlopeFactor = recipe.slopeScaledDepthBias;
    raster.lineWidth = 1.0f;
    VkPipelineMultisampleStateCreateInfo multisample = {};
    multisample.sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO;
    multisample.rasterizationSamples = VkSampleCountFlagBits(qMax(1, recipe.sampleCount));
    VkPipelineDepthStencilStateCreateInfo depth = {};
    depth.sType = VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO;
    depth.depthTestEnable = recipe.depthTest;
    depth.depthWriteEnable = recipe.depthWrite;
    depth.depthCompareOp = VkCompareOp(int(recipe.depthOp));
    QVarLengthArray<VkPipelineColorBlendAttachmentState, 8> blends;
    for (const QRhiGraphicsPipeline::TargetBlend &b : recipe.blends) {
        VkPipelineColorBlendAttachmentState a = {};
        a.blendEnable = b.enable;
        a.srcColorBlendFactor = VkBlendFactor(int(b.srcColor));
        a.dstColorBlendFactor = VkBlendFactor(int(b.dstColor));
        a.colorBlendOp = VkBlendOp(int(b.opColor));
        a.srcAlphaBlendFactor = VkBlendFactor(int(b.srcAlpha));
        a.dstAlphaBlendFactor = VkBlendFactor(int(b.dstAlpha));
        a.alphaBlendOp = VkBlendOp(int(b.opAlpha));
        a.colorWriteMask = VkColorComponentFlags(b.colorWrite.toInt());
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
    info.layout = reinterpret_cast<VkPipelineLayout>(quintptr(layout.layout));
    info.renderPass = native->renderPass;
    VkPipeline pipeline = VK_NULL_HANDLE;
    if (result == VK_SUCCESS) {
        passThrough(recipe, owner, [&] {
            // Without a pipeline cache: QRhi shares its own with nobody, and the driver's store keeps every compile.
            result = functions->vkCreateGraphicsPipelines(device, VK_NULL_HANDLE, 1, &info, nullptr, &pipeline);
            return result == VK_SUCCESS && pipeline;
        });
    }
    for (const VkShaderModule module : modules)
        functions->vkDestroyShaderModule(device, module, nullptr); // a made pipeline needs them no more
    if (result != VK_SUCCESS || !pipeline) {
        *why = QStringLiteral("VkResult %1").arg(int(result));
        return 0;
    }
    return quint64(reinterpret_cast<quintptr>(pipeline));
}

QByteArray pipelineKey(const void *pipeline)
{
    Door &d = door();
    QMutexLocker lock(&d.mutex);
    return d.held.value(pipeline).key;
}

void pipelinesUsed(const QList<QByteArray> &keys, const QByteArray &label)
{
    if (keys.isEmpty())
        return;
    Door &d = door();
    QMutexLocker lock(&d.mutex);
    for (const QByteArray &key : keys)
        tellUse(d, label, key);
}

void pipelinesUsedBy(const void *user, const QByteArray &label)
{
    Door &d = door();
    QMutexLocker lock(&d.mutex);
    for (auto it = d.held.cbegin(); it != d.held.cend(); ++it) {
        if (it->user == user)
            tellUse(d, label, it->key);
    }
}

void pipelineGone(const void *pipeline) noexcept
{
    Door &d = door();
    QMutexLocker lock(&d.mutex);
    d.held.remove(pipeline);
}

PipelineNotes takePipelineNotes()
{
    Door &d = door();
    QMutexLocker lock(&d.mutex);
    PipelineNotes out;
    std::swap(out, d.waiting);
    return out;
}

int pipelinesInFlight()
{
    return g_inFlight.loadAcquire();
}

QJsonObject pipelineDoorJson()
{
    Door &d = door();
    QMutexLocker lock(&d.mutex);
    QJsonObject askers;
    QSet<QByteArray> keys;
    for (int a = 0; a < kPipelineAskers; ++a) {
        const Tally &t = d.tallies[a];
        askers.insert(QLatin1String(pipelineAskerName(PipelineAsker(a))),
                      QJsonObject { { QStringLiteral("made"), double(t.made) },
                                    { QStringLiteral("failed"), double(t.failed) },
                                    { QStringLiteral("long"), double(t.longOnes) },
                                    { QStringLiteral("ms"), t.ms },
                                    { QStringLiteral("longest_ms"), t.longest },
                                    { QStringLiteral("keys"), double(d.known[a].size()) } });
        keys.unite(d.known[a]);
    }
    QJsonObject without;
    for (auto it = d.without.cbegin(); it != d.without.cend(); ++it)
        without.insert(it.key(), it.value());
    return { { QStringLiteral("in_flight"), pipelinesInFlight() },
             { QStringLiteral("askers"), askers },
             { QStringLiteral("long_ms"), kLongCompileMs },
             { QStringLiteral("keys"), double(keys.size()) },
             { QStringLiteral("held"), double(d.held.size()) },
             { QStringLiteral("waiting"), double(d.waiting.pipelines.size()) },
             { QStringLiteral("without_recipe"), without },
             { QStringLiteral("shader_codes_hashed"), shaderCodesHashed() },
             { QStringLiteral("salt"), double(g_salt.loadAcquire()) },
             { QStringLiteral("recipe_form"), double(kRecipeForm) },
             { QStringLiteral("qt"), QString::fromLatin1(qVersion()) } };
}

quint32 pipelineSalt()
{
    return g_salt.loadAcquire();
}

void setPipelineSalt(quint32 salt)
{
    g_salt.storeRelease(salt);
}

} // namespace srpss_core
