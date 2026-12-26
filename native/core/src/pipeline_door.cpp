#include "pipeline_door.h"

#include "core_shader_files.h"
#include "mesh_shader_pass.h"
#include "rhi_owned.h"

#include <rhi/qrhi_platform.h>

#include <QtCore/QAtomicInteger>
#include <QtCore/QElapsedTimer>
#include <QtCore/QHash>
#include <QtCore/QJsonArray>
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

QRhiShaderStage salted(const QRhiShaderStage &stage, quint32 salt)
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
        given.append(salted(stage, salt));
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
    pipeline->setShaderStage(salted(shipped, salt));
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

void setPipelineSalt(quint32 salt)
{
    g_salt.storeRelease(salt);
}

// ------------------------------------------------------------------------------------------------ the self-test

// On QRhi's Null backend, which creates whatever is set right and asks no driver.
namespace {

using P = QRhiGraphicsPipeline;

QString hexOf(const QByteArray &bytes)
{
    return QString::fromLatin1(bytes.toHex());
}

template <typename Change>
void changeBlend(P *p, Change change)
{
    P::TargetBlend b = *p->targetBlendAt(0);
    change(b);
    p->setTargetBlends({ b });
}

template <typename Change>
void changeInput(P *p, Change change)
{
    const QRhiVertexInputLayout layout = p->vertexInputLayout();
    QRhiVertexInputBinding stream = *layout.bindingAt(0);
    QRhiVertexInputAttribute attribute = *layout.attributeAt(0);
    change(stream, attribute);
    QRhiVertexInputLayout changed;
    changed.setBindings({ stream });
    changed.setAttributes({ attribute });
    p->setVertexInputLayout(changed);
}

template <typename Change>
P::StencilOpState changedStencil(P::StencilOpState state, Change change)
{
    change(state);
    return state;
}

// Every state a driver compiles into a pipeline, each changed alone: none may leave the key as it was.
const struct { const char *name; void (*change)(P *); } kStates[] = {
    { "as it is", [](P *) {} },
    { "flags", [](P *p) { p->setFlags(P::UsesScissor); } },
    { "topology", [](P *p) { p->setTopology(P::TriangleStrip); } },
    { "culling", [](P *p) { p->setCullMode(P::Back); } },
    { "front face", [](P *p) { p->setFrontFace(P::CW); } },
    { "blend", [](P *p) { changeBlend(p, [](P::TargetBlend &b) { b.enable = true; }); } },
    { "blend mask", [](P *p) { changeBlend(p, [](P::TargetBlend &b) { b.colorWrite = P::R; }); } },
    { "blend source", [](P *p) { changeBlend(p, [](P::TargetBlend &b) { b.srcColor = P::SrcAlpha; }); } },
    { "blend target", [](P *p) { changeBlend(p, [](P::TargetBlend &b) { b.dstColor = P::One; }); } },
    { "blend operation", [](P *p) { changeBlend(p, [](P::TargetBlend &b) { b.opColor = P::Max; }); } },
    { "alpha source", [](P *p) { changeBlend(p, [](P::TargetBlend &b) { b.srcAlpha = P::Zero; }); } },
    { "alpha target", [](P *p) { changeBlend(p, [](P::TargetBlend &b) { b.dstAlpha = P::Zero; }); } },
    { "alpha operation", [](P *p) { changeBlend(p, [](P::TargetBlend &b) { b.opAlpha = P::Min; }); } },
    { "two attachments", [](P *p) { p->setTargetBlends({ P::TargetBlend(), P::TargetBlend() }); } },
    { "depth test", [](P *p) { p->setDepthTest(true); } },
    { "depth write", [](P *p) { p->setDepthWrite(true); } },
    { "depth clamp", [](P *p) { p->setDepthClamp(true); } },
    { "depth comparison", [](P *p) { p->setDepthOp(P::GreaterOrEqual); } },
    { "depth bias", [](P *p) { p->setDepthBias(-3); } },
    { "slope bias", [](P *p) { p->setSlopeScaledDepthBias(1.5f); } },
    { "stencil test", [](P *p) { p->setStencilTest(true); } },
    { "stencil front", [](P *p) {
          p->setStencilFront(changedStencil(p->stencilFront(), [](P::StencilOpState &s) { s.failOp = P::Invert; }));
      } },
    { "stencil front depth", [](P *p) {
          p->setStencilFront(changedStencil(p->stencilFront(), [](P::StencilOpState &s) { s.depthFailOp = P::Invert; }));
      } },
    { "stencil front pass", [](P *p) {
          p->setStencilFront(changedStencil(p->stencilFront(), [](P::StencilOpState &s) { s.passOp = P::Invert; }));
      } },
    { "stencil front comparison", [](P *p) {
          p->setStencilFront(changedStencil(p->stencilFront(), [](P::StencilOpState &s) { s.compareOp = P::Never; }));
      } },
    { "stencil back", [](P *p) {
          p->setStencilBack(changedStencil(p->stencilBack(), [](P::StencilOpState &s) { s.failOp = P::Invert; }));
      } },
    { "stencil read mask", [](P *p) { p->setStencilReadMask(0x0F); } },
    { "stencil write mask", [](P *p) { p->setStencilWriteMask(0x0F); } },
    { "samples", [](P *p) { p->setSampleCount(4); } },
    { "line width", [](P *p) { p->setLineWidth(2.0f); } },
    { "patch", [](P *p) { p->setPatchControlPointCount(4); } },
    { "polygon mode", [](P *p) { p->setPolygonMode(P::Line); } },
    { "stride", [](P *p) {
          changeInput(p, [](QRhiVertexInputBinding &s, QRhiVertexInputAttribute &) { s.setStride(20); });
      } },
    { "per instance", [](P *p) {
          changeInput(p, [](QRhiVertexInputBinding &s, QRhiVertexInputAttribute &) {
              s.setClassification(QRhiVertexInputBinding::PerInstance);
          });
      } },
    { "step rate", [](P *p) {
          changeInput(p, [](QRhiVertexInputBinding &s, QRhiVertexInputAttribute &) { s.setInstanceStepRate(2); });
      } },
    { "attribute format", [](P *p) {
          changeInput(p, [](QRhiVertexInputBinding &, QRhiVertexInputAttribute &a) {
              a.setFormat(QRhiVertexInputAttribute::Half2);
          });
      } },
    { "attribute offset", [](P *p) {
          changeInput(p, [](QRhiVertexInputBinding &, QRhiVertexInputAttribute &a) { a.setOffset(4); });
      } },
    { "attribute location", [](P *p) {
          changeInput(p, [](QRhiVertexInputBinding &, QRhiVertexInputAttribute &a) { a.setLocation(1); });
      } },
    { "attribute slice", [](P *p) {
          changeInput(p, [](QRhiVertexInputBinding &, QRhiVertexInputAttribute &a) { a.setMatrixSlice(0); });
      } },
    { "fragment shader", [](P *p) {
          p->setShaderStages({ *p->shaderStageAt(0), { QRhiShaderStage::Fragment,
                                                       shaderFrom(scene_nearest_frag_qsb, scene_nearest_frag_qsb_size) } });
      } },
};

// A render pass that says what it is told: the Null backend's own says nothing, and no key would show it.
class SaidPass final : public QRhiRenderPassDescriptor
{
public:
    explicit SaidPass(const QList<quint32> &format) : QRhiRenderPassDescriptor(nullptr), m_format(format) {}
    void destroy() override {}
    bool isCompatible(const QRhiRenderPassDescriptor *other) const override
    {
        return other && other->serializedFormat() == m_format;
    }
    QRhiRenderPassDescriptor *newCompatibleRenderPassDescriptor() const override { return new SaidPass(m_format); }
    QVector<quint32> serializedFormat() const override { return m_format; }

private:
    const QList<quint32> m_format;
};

// Qt's form of a Vulkan render pass with one colour attachment of this VkFormat, never resolved.
QList<quint32> onePass(VkFormat format)
{
    return { 0, 1, 1, 0, 0, 0, 0,
             0, quint32(format), 1, quint32(VK_ATTACHMENT_LOAD_OP_CLEAR), quint32(VK_ATTACHMENT_STORE_OP_STORE),
             quint32(VK_ATTACHMENT_LOAD_OP_DONT_CARE), quint32(VK_ATTACHMENT_STORE_OP_DONT_CARE),
             quint32(VK_IMAGE_LAYOUT_UNDEFINED), quint32(VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL),
             VK_ATTACHMENT_UNUSED, 0, 0, 0, 0, 0, 0, 0, 0 };
}

// The head of a mesh or task stage as a compiler writes it, without what it would do: the core has none of its own.
QByteArray stageHead(bool task, quint32 triangles = 126)
{
    const auto op = [](quint32 words, quint32 code) { return words << 16 | code; };
    QList<quint32> words { 0x07230203u, 0x00010400u, 0u, 8u, 0u,   // SPIR-V 1.4
                           op(2, 17), 5283u,                      // OpCapability MeshShadingEXT
                           op(3, 14), 0u, 1u,                     // OpMemoryModel Logical GLSL450
                           op(5, 15), task ? 5364u : 5365u, 1u, 0x6e69616du, 0u, // OpEntryPoint "main"
                           op(6, 16), 1u, 17u, 32u, 1u, 1u };     // LocalSize
    if (!task) {
        words << op(4, 16) << 1u << 26u << 64u                    // OutputVertices
              << op(4, 16) << 1u << 5270u << triangles            // OutputPrimitivesEXT
              << op(3, 16) << 1u << 5298u;                        // OutputTrianglesEXT
    }
    return QByteArray(reinterpret_cast<const char *>(words.constData()), words.size() * 4);
}

class SelfTest
{
public:
    explicit SelfTest(QRhi *rhi) : m_rhi(rhi) {}

    bool setUp()
    {
        m_block.reset(m_rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, 1024));
        m_store.reset(m_rhi->newBuffer(QRhiBuffer::Static, QRhiBuffer::StorageBuffer, 1024));
        m_texture.reset(m_rhi->newTexture(QRhiTexture::RGBA8, QSize(4, 4), 1, QRhiTexture::RenderTarget));
        m_sampler.reset(m_rhi->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::None,
                                          QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
        if (!m_block->create() || !m_store->create() || !m_texture->create() || !m_sampler->create())
            return false;
        m_target.reset(m_rhi->newTextureRenderTarget({ QRhiColorAttachment(m_texture.get()) }));
        m_pass.reset(m_target->newCompatibleRenderPassDescriptor());
        m_target->setRenderPassDescriptor(m_pass.get());
        m_set = bindings({ B::uniformBuffer(0, kBoth, m_block.get()),
                           B::sampledTexture(1, B::FragmentStage, m_texture.get(), m_sampler.get()) });
        m_storeSet = bindings({ B::bufferLoadStore(0, B::ComputeStage, m_store.get()) });
        return m_target->create() && m_set && m_storeSet;
    }

    // Every state and every binding's own, each as the bytes, read back, its shaders found, and made a pipeline again.
    QJsonObject keys()
    {
        QJsonObject out;
        for (const auto &state : kStates) {
            const RhiOwned<P> pipeline = triangle();
            state.change(pipeline.get());
            out.insert(QLatin1String(state.name), again(pipelineRecipe(pipeline.get())));
        }
        const struct { const char *name; VkFormat format; } passes[] = {
            { "render pass", VK_FORMAT_R8G8B8A8_UNORM }, { "render pass's format", VK_FORMAT_R16G16B16A16_SFLOAT } };
        for (const auto &row : passes) {
            SaidPass pass(onePass(row.format));
            const RhiOwned<P> pipeline = triangle();
            pipeline->setRenderPassDescriptor(&pass);
            out.insert(QLatin1String(row.name), again(pipelineRecipe(pipeline.get())));
        }
        const B::TextureAndSampler one { m_texture.get(), m_sampler.get() };
        const B::TextureAndSampler two[] = { one, one };
        const B texture = B::sampledTexture(1, B::FragmentStage, m_texture.get(), m_sampler.get());
        const struct { const char *name; QList<B> set; } sets[] = {
            { "binding's stage", { B::uniformBuffer(0, B::VertexStage, m_block.get()), texture } },
            { "binding's offset", { B::uniformBufferWithDynamicOffset(0, kBoth, m_block.get(), 256), texture } },
            { "binding's number", { B::uniformBuffer(2, kBoth, m_block.get()), texture } },
            { "binding's kind", { B::bufferLoad(0, kBoth, m_store.get()), texture } },
            { "binding's array", { B::uniformBuffer(0, kBoth, m_block.get()),
                                   B::sampledTextures(1, B::FragmentStage, 2, two) } },
            { "a binding less", { texture } },
        };
        for (const auto &row : sets) {
            const RhiOwned<QRhiShaderResourceBindings> set = bindings(row.set);
            const RhiOwned<P> pipeline = triangle();
            pipeline->setShaderResourceBindings(set.get());
            out.insert(QLatin1String(row.name), again(pipelineRecipe(pipeline.get())));
        }
        const RhiOwned<QRhiComputePipeline> compute { doorComputePipeline(m_rhi) };
        compute->setShaderStage({ QRhiShaderStage::Compute, shaderFrom(storage_clear_comp_qsb, storage_clear_comp_qsb_size) });
        compute->setShaderResourceBindings(m_storeSet.get());
        out.insert(QStringLiteral("compute"), again(pipelineRecipe(compute.get())));
        out.insert(QStringLiteral("mesh"), again(meshRecipe({ stageHead(false) })));
        out.insert(QStringLiteral("mesh limits"), again(meshRecipe({ stageHead(false, 127) })));
        out.insert(QStringLiteral("mesh task"), again(meshRecipe({ stageHead(false), stageHead(true) })));
        PipelineRecipe depth = meshRecipe({ stageHead(false) });  // a mesh pass's depth-only first run
        depth.stages.removeFirst();                               // its fragment stage
        for (P::TargetBlend &blend : depth.blends)
            blend.colorWrite = P::ColorMask();
        out.insert(QStringLiteral("mesh depth alone"), again(depth));
        return out;
    }

    // What this device is refused, each with its reason.
    QJsonObject fits()
    {
        QJsonObject out;
        const RhiOwned<P> pipeline = triangle();
        const PipelineRecipe plain = pipelineRecipe(pipeline.get());
        const auto tell = [this, &out](const char *name, const PipelineRecipe &recipe) {
            QString why;
            const bool fit = recipeFits(m_rhi, recipe, &why);
            out.insert(QLatin1String(name), QJsonArray { fit, why });
        };
        tell("plain", plain);
        PipelineRecipe other = plain;
        other.sampleCount = 4;
        tell("samples", other);
        other = plain;
        other.backend = int(QRhi::Vulkan);
        tell("backend", other);
        tell("mesh", meshRecipe({ stageHead(false) }));
        return out;
    }

    // What the door keeps of who asked: a list of what each step left to take. A depth bias no run had before makes the
    // key new to this process.
    QJsonArray notes()
    {
        static QAtomicInteger<int> runs { 0 };
        m_bias = 1000 + runs.fetchAndAddOrdered(1);
        QJsonArray steps;
        const auto taken = [&steps](const char *name) {
            const PipelineNotes notes = takePipelineNotes();
            QJsonArray pipelines, uses;
            for (const PipelineNote &n : notes.pipelines)
                pipelines.append(QJsonArray { hexOf(n.key), QLatin1String(pipelineAskerName(n.asker)),
                                              recipeKey(n.recipe) == n.key });
            for (const PipelineUse &u : notes.uses)
                uses.append(QJsonArray { QString::fromUtf8(u.label), hexOf(u.key) });
            const QJsonObject state = pipelineDoorJson();
            steps.append(QJsonObject { { QStringLiteral("step"), QLatin1String(name) },
                                       { QStringLiteral("pipelines"), pipelines },
                                       { QStringLiteral("uses"), uses },
                                       { QStringLiteral("held"), state.value(QLatin1String("held")) },
                                       { QStringLiteral("askers"), state.value(QLatin1String("askers")) },
                                       { QStringLiteral("without_recipe"),
                                         state.value(QLatin1String("without_recipe")) } });
        };
        taken("start");
        RhiOwned<P> kept, second;
        {
            const PipelineScope scope(PipelineAsker::Window, QByteArrayLiteral("first"), this);
            kept = made();
            second = made();
            taken("two of one key");
        }
        {
            const PipelineScope scope(PipelineAsker::Twin);
            const RhiOwned<P> twin = made();
            taken("a twin of it");
        }
        {
            const PipelineScope scope(PipelineAsker::Window, QByteArrayLiteral("first"), this);
            const RhiOwned<P> third = made();
            taken("a third by the same");
        }
        pipelinesUsedBy(this, QByteArrayLiteral("second"));
        taken("held by its user under another label");
        const QList<QByteArray> keys { pipelineKey(kept.get()) };
        pipelinesUsed(keys, QByteArrayLiteral("third"));
        pipelinesUsed(keys, QByteArrayLiteral("third"));
        taken("used, not made");
        kept.reset();
        second.reset();
        pipelinesUsedBy(this, QByteArrayLiteral("fourth"));
        taken("gone");
        pipelinesUsed(keys, QByteArrayLiteral("fifth"));
        taken("gone, and what it made still used");
        const RhiOwned<P> pipeline = triangle();
        passThrough(pipelineRecipe(pipeline.get()), pipeline.get(), [] { return false; });
        taken("one that failed");
        pipeline->setMultiViewCount(2);
        passThrough(pipelineRecipe(pipeline.get()), nullptr, [] { return true; });
        taken("one no recipe holds");
        m_bias = 0;
        return steps;
    }

    QJsonObject inFlight()
    {
        const int before = pipelinesInFlight();
        int inside = 0, nested = 0;
        const PipelineRecipe none = {};
        passThrough(none, nullptr, [&] {
            inside = pipelinesInFlight();
            return passThrough(none, nullptr, [&] {
                nested = pipelinesInFlight();
                return false;
            });
        });
        return { { QStringLiteral("before"), before }, { QStringLiteral("inside"), inside },
                 { QStringLiteral("two"), nested }, { QStringLiteral("after"), pipelinesInFlight() } };
    }

    // The code before and after, and that a salted create leaves the pipeline and its key as they were.
    QJsonObject salt(quint32 number)
    {
        const quint32 before = g_salt.loadAcquire();
        const RhiOwned<P> pipeline = triangle();
        const QByteArray bytes = recipeBytes(pipelineRecipe(pipeline.get()));
        const QShader vertex = pipeline->shaderStageAt(0)->shader();
        const QShaderKey key(QShader::SpirvShader, QShaderVersion(100));
        setPipelineSalt(number);
        const bool created = createPipeline(pipeline.get());
        setPipelineSalt(before);
        const QShader given = salted(QRhiShaderStage(QRhiShaderStage::Vertex, vertex), number).shader();
        return { { QStringLiteral("created"), created },
                 { QStringLiteral("same_recipe"), recipeBytes(pipelineRecipe(pipeline.get())) == bytes },
                 { QStringLiteral("same_shader"), pipeline->shaderStageAt(0)->shader() == vertex },
                 { QStringLiteral("plain"), hexOf(vertex.shader(key).shader()) },
                 { QStringLiteral("salted"), hexOf(given.shader(key).shader()) } };
    }

private:
    using B = QRhiShaderResourceBinding;
    static constexpr B::StageFlags kBoth = B::StageFlags(B::VertexStage | B::FragmentStage);

    RhiOwned<QRhiShaderResourceBindings> bindings(const QList<B> &list) const
    {
        RhiOwned<QRhiShaderResourceBindings> set(m_rhi->newShaderResourceBindings());
        set->setBindings(list.cbegin(), list.cend());
        if (!set->create())
            set.reset();
        return set;
    }

    RhiOwned<P> triangle() const
    {
        RhiOwned<P> p { doorGraphicsPipeline(m_rhi) };
        p->setShaderStages({ { QRhiShaderStage::Vertex, shaderFrom(mode_vert_qsb, mode_vert_qsb_size) },
                             { QRhiShaderStage::Fragment, shaderFrom(clear_frag_qsb, clear_frag_qsb_size) } });
        QRhiVertexInputLayout input;
        input.setBindings({ QRhiVertexInputBinding(16) });
        input.setAttributes({ QRhiVertexInputAttribute(0, 0, QRhiVertexInputAttribute::Float2, 0) });
        p->setVertexInputLayout(input);
        p->setTargetBlends({ P::TargetBlend() });
        p->setDepthBias(m_bias);
        p->setShaderResourceBindings(m_set.get());
        p->setRenderPassDescriptor(m_pass.get());
        return p;
    }

    RhiOwned<P> made() const
    {
        RhiOwned<P> p = triangle();
        createPipeline(p.get());
        return p;
    }

    // The triangle's recipe with a mesh stage, and a task stage where there is one, for its vertex stage.
    PipelineRecipe meshRecipe(const QList<QByteArray> &stages) const
    {
        const RhiOwned<P> pipeline = triangle();
        PipelineRecipe r = pipelineRecipe(pipeline.get());
        r.kind = PipelineKind::Mesh;
        r.input = QRhiVertexInputLayout();
        RecipeStage &fragment = r.stages.last();
        fragment.spirv = fragment.shader.shader(QShaderKey(QShader::SpirvShader, QShaderVersion(100))).shader();
        fragment.shader = QShader();
        r.stages.removeFirst();
        for (RecipeBinding &b : r.bindings) {
            if (b.stages & quint32(B::VertexStage))
                b.stages ^= quint32(B::VertexStage) | 1u << kMeshStage;
        }
        for (qsizetype i = 0; i < stages.size(); ++i) {
            RecipeStage stage;
            stage.type = i ? kTaskStage : kMeshStage;
            stage.spirv = stages.at(i);
            r.stages.append(stage);
            readMeshStage(stage.spirv, i > 0, i ? &r.task : &r.mesh, &r.why);
        }
        return r;
    }

    QJsonObject again(const PipelineRecipe &recipe) const
    {
        const QByteArray bytes = recipeBytes(recipe);
        PipelineRecipe read;
        QString why = recipe.why;
        QList<QByteArray> packs;
        QJsonArray told;
        for (const RecipeStage &stage : recipe.stages) {
            if (stage.spirv.isEmpty())
                continue;                     // the core's own
            packs.append(stage.spirv);        // a mesh pass's stages come as bare code
            told.append(hexOf(stage.spirv));
        }
        const bool same = !bytes.isEmpty() && readRecipe(bytes, &read, &why) && supplyRecipe(&read, packs, &why)
            && remade(read) == bytes;
        return { { QStringLiteral("key"), hexOf(recipeKey(bytes)) }, { QStringLiteral("again"), same },
                 { QStringLiteral("bytes"), hexOf(bytes) }, { QStringLiteral("packs"), told },
                 { QStringLiteral("why"), why } };
    }

    // The bytes of a pipeline configured from what was read: nothing of them but its bindings is carried over.
    QByteArray remade(const PipelineRecipe &read) const
    {
        if (read.kind == PipelineKind::Mesh) {
            PipelineRecipe fresh = read;
            fresh.capabilities.clear();
            for (RecipeStage &stage : fresh.stages)
                stage.code.clear();           // named anew, from the code that was found
            return recipeBytes(fresh);
        }
        PipelineRecipe whole = [this, &read] {
            if (read.kind == PipelineKind::Compute) {
                const RhiOwned<QRhiComputePipeline> p { doorComputePipeline(m_rhi) };
                configurePipeline(read, p.get());
                p->setShaderResourceBindings(m_storeSet.get());
                return pipelineRecipe(p.get());
            }
            SaidPass pass(read.renderPass);
            const RhiOwned<P> p { doorGraphicsPipeline(m_rhi) };
            configurePipeline(read, p.get());
            p->setShaderResourceBindings(m_set.get());
            p->setRenderPassDescriptor(&pass);
            return pipelineRecipe(p.get());
        }();
        whole.bindings = read.bindings;       // the workshop makes the set from these (pipeline_prime.cpp)
        return recipeBytes(whole);
    }

    QRhi *const m_rhi;
    int m_bias = 0;
    RhiOwned<QRhiBuffer> m_block;
    RhiOwned<QRhiBuffer> m_store;
    RhiOwned<QRhiTexture> m_texture;
    RhiOwned<QRhiSampler> m_sampler;
    RhiOwned<QRhiShaderResourceBindings> m_set;
    RhiOwned<QRhiShaderResourceBindings> m_storeSet;
    RhiOwned<QRhiTextureRenderTarget> m_target;
    RhiOwned<QRhiRenderPassDescriptor> m_pass;
};

} // namespace

QJsonObject pipelineDoorSelfTestJson(quint32 salt)
{
    QRhiNullInitParams params;
    const std::unique_ptr<QRhi> rhi(QRhi::create(QRhi::Null, &params));
    if (!rhi)
        return { { QStringLiteral("error"), QStringLiteral("no Null QRhi") } };
    SelfTest test(rhi.get());
    if (!test.setUp())
        return { { QStringLiteral("error"), QStringLiteral("the Null QRhi made no set, texture or target") } };
    return { { QStringLiteral("keys"), test.keys() },
             { QStringLiteral("fits"), test.fits() },
             { QStringLiteral("notes"), test.notes() },
             { QStringLiteral("in_flight"), test.inFlight() },
             { QStringLiteral("salt"), test.salt(salt) } };
}

} // namespace srpss_core
