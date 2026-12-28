// The door's self test: pipeline_door_harness.h has the contract.
#include "pipeline_door_harness.h"

#include "core_shader_files.h"
#include "mesh_shader_pass.h"
#include "pipeline_door.h"
#include "pipeline_recipe.h"
#include "rhi_owned.h"

#include <rhi/qrhi_platform.h>

#include <QtCore/QAtomicInteger>
#include <QtCore/QJsonArray>

#include <cstring>
#include <memory>
#include <utility>

#ifndef VK_NO_PROTOTYPES
#define VK_NO_PROTOTYPES
#endif
#include <vulkan/vulkan.h>

namespace srpss_core {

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
        throughTheDoor(pipelineRecipe(pipeline.get()), pipeline.get(), [](void *) { return false; });
        taken("one that failed");
        pipeline->setMultiViewCount(2);
        throughTheDoor(pipelineRecipe(pipeline.get()), nullptr, [](void *) { return true; });
        taken("one no recipe holds");
        m_bias = 0;
        return steps;
    }

    QJsonObject inFlight()
    {
        struct Counts { int inside = 0, nested = 0; } counts;
        const int before = pipelinesInFlight();
        throughTheDoor({}, nullptr, [](void *outer) {
            static_cast<Counts *>(outer)->inside = pipelinesInFlight();
            return throughTheDoor({}, nullptr, [](void *inner) {
                static_cast<Counts *>(inner)->nested = pipelinesInFlight();
                return false;
            }, outer);
        }, &counts);
        return { { QStringLiteral("before"), before }, { QStringLiteral("inside"), counts.inside },
                 { QStringLiteral("two"), counts.nested }, { QStringLiteral("after"), pipelinesInFlight() } };
    }

    // The code before and after, and that a salted create leaves the pipeline and its key as they were.
    QJsonObject salt(quint32 number)
    {
        const quint32 before = pipelineSalt();
        const RhiOwned<P> pipeline = triangle();
        const QByteArray bytes = recipeBytes(pipelineRecipe(pipeline.get()));
        const QShader vertex = pipeline->shaderStageAt(0)->shader();
        const QShaderKey key(QShader::SpirvShader, QShaderVersion(100));
        setPipelineSalt(number);
        const bool created = createPipeline(pipeline.get());
        setPipelineSalt(before);
        const QShader given = saltedStage(QRhiShaderStage(QRhiShaderStage::Vertex, vertex), number).shader();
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
