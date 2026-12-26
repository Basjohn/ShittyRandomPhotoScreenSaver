#include "pipeline_recipe.h"

#include "core_shader_files.h"
#include "mesh_shader_pass.h"
#include "scene_targets.h"
#include "vulkan_context.h"

#include <rhi/qrhi_platform.h>

#include <QtCore/QCryptographicHash>
#include <QtCore/QHash>
#include <QtCore/QJsonArray>
#include <QtCore/QMutex>
#include <QtCore/QtEndian>

#include <algorithm>
#include <cstring>
#include <iterator>
#include <type_traits>
#include <utility>

namespace srpss_core {

namespace {

constexpr quint32 kRecipeMagic = 0x52505253u; // "SRPR"
constexpr qsizetype kNameBytes = 32;
constexpr quint32 kSpirvMagic = 0x07230203u;
constexpr quint32 kOpExtension = 10, kOpExtInstImport = 11, kOpMemoryModel = 14, kOpEntryPoint = 15,
                  kOpCapability = 17;

// ---------------------------------------------------------------------------------------------- a shader's name

struct ShaderCode
{
    QByteArray name;                         // BLAKE2b-256
    QList<quint32> capabilities;             // sorted
    QList<quint32> mains;                    // the execution models of its entry points named main
};

QMutex &codesMutex()
{
    static QMutex &mutex = *new QMutex;      // a module global outlives the process's teardown
    return mutex;
}

// By two seeds of Qt's own hash (128 bits, a memory read's speed), so no code itself is kept.
using CodeHash = std::pair<size_t, size_t>;
QHash<CodeHash, ShaderCode> &codes()
{
    static QHash<CodeHash, ShaderCode> &known = *new QHash<CodeHash, ShaderCode>;
    return known;
}

bool isSpirv(const QByteArray &bytes)
{
    quint32 magic = 0;
    if (bytes.size() < 20 || bytes.size() % 4)
        return false;
    std::memcpy(&magic, bytes.constData(), sizeof(magic));
    return magic == kSpirvMagic;
}

// What the module says at its head, in the order SPIR-V prescribes: its capabilities, its extensions and memory model,
// its entry points.
void readHead(const QByteArray &spirv, ShaderCode *out)
{
    const qsizetype size = spirv.size() / 4;
    const auto word = [&spirv](qsizetype at) {
        quint32 value = 0;
        std::memcpy(&value, spirv.constData() + at * 4, sizeof(value));
        return value;
    };
    for (qsizetype at = 5; at < size;) {
        const quint32 count = word(at) >> 16, op = word(at) & 0xffffu;
        if (count < 2 || at + qsizetype(count) > size)
            break;
        if (op == kOpCapability) {
            if (!out->capabilities.contains(word(at + 1)))
                out->capabilities.append(word(at + 1));
        } else if (op == kOpEntryPoint) {
            if (count > 3 && std::strncmp(spirv.constData() + (at + 3) * 4, "main", size_t(count - 3) * 4) == 0)
                out->mains.append(word(at + 1));
        } else if (op != kOpExtension && op != kOpExtInstImport && op != kOpMemoryModel) {
            break;
        }
        at += count;
    }
    std::sort(out->capabilities.begin(), out->capabilities.end());
}

ShaderCode shaderCode(const QByteArray &spirv)
{
    if (!isSpirv(spirv))
        return {};
    const CodeHash hash(qHash(spirv, size_t(0)), qHash(spirv, size_t(0x9e3779b9u)));
    {
        QMutexLocker lock(&codesMutex());
        const auto found = codes().constFind(hash);
        if (found != codes().cend())
            return found.value();
    }
    ShaderCode code;
    code.name = QCryptographicHash::hash(spirv, QCryptographicHash::Blake2b_256);
    readHead(spirv, &code);
    QMutexLocker lock(&codesMutex());
    codes().insert(hash, code);
    return code;
}

QByteArray spirvOf(const QShader &shader, QShader::Variant variant)
{
    return shader.shader(QShaderKey(QShader::SpirvShader, QShaderVersion(100), variant)).shader();
}

QByteArray stageCode(const RecipeStage &stage)
{
    return stage.spirv.isEmpty() ? spirvOf(stage.shader, stage.variant) : stage.spirv;
}

// A pack's code, with the pack unpacked where it is a .qsb.
QByteArray packCode(const QByteArray &pack, QShader *shader)
{
    if (isSpirv(pack))
        return pack;
    *shader = QShader::fromSerialized(pack);
    return spirvOf(*shader, QShader::StandardShader);
}

// The stages named and the capabilities they ask together. False: one holds no SPIR-V.
bool nameStages(PipelineRecipe *r)
{
    for (RecipeStage &stage : r->stages) {
        if (stage.code.size() == kNameBytes)
            continue;
        const ShaderCode code = shaderCode(stageCode(stage));
        if (code.name.isEmpty())
            return false;
        stage.code = code.name;
        for (const quint32 capability : code.capabilities) {
            if (!r->capabilities.contains(capability))
                r->capabilities.append(capability);
        }
    }
    std::sort(r->capabilities.begin(), r->capabilities.end());
    return true;
}

// ------------------------------------------------------------------------------------------------------ the bytes

// Every value one little-endian word, written or read by the same calls. A value out of its bounds ends the reading.
class Fields
{
public:
    explicit Fields(QByteArray *out) : m_out(out) {}
    explicit Fields(const QByteArray &in) : m_in(in) {}

    bool ok() const { return m_why.isEmpty(); }
    QString why() const { return m_why; }
    bool atEnd() const { return m_at == m_in.size(); }

    void word(quint32 &value)
    {
        if (m_out) {
            const quint32 little = qToLittleEndian(value);
            m_out->append(reinterpret_cast<const char *>(&little), sizeof(little));
        } else if (m_at + 4 > m_in.size()) {
            refuse(QStringLiteral("it ends too early"));
            value = 0;
        } else {
            value = qFromLittleEndian<quint32>(m_in.constData() + m_at);
            m_at += 4;
        }
    }
    template <typename Number>               // an int or an enumeration
    void number(Number &value, int low, int high, const char *what)
    {
        quint32 raw = quint32(int(value));
        word(raw);
        if (m_out)
            return;
        const int read = int(raw);
        if (read < low || read > high)
            refuse(QStringLiteral("its %1 is %2").arg(QLatin1String(what)).arg(read));
        else
            value = Number(read);
    }
    void flag(bool &value, const char *what)
    {
        int raw = value ? 1 : 0;
        number(raw, 0, 1, what);
        value = raw != 0;
    }
    void real(float &value)
    {
        quint32 raw = 0;
        std::memcpy(&raw, &value, sizeof(raw));
        word(raw);
        std::memcpy(&value, &raw, sizeof(raw));
    }
    void name(QByteArray &value)
    {
        if (m_out) {
            m_out->append(value);
        } else if (m_at + kNameBytes > m_in.size()) {
            refuse(QStringLiteral("it ends too early"));
        } else {
            value = m_in.mid(m_at, kNameBytes);
            m_at += kNameBytes;
        }
    }
    template <typename Item, typename Each>
    void list(QList<Item> &items, int most, const char *what, Each each)
    {
        int count = int(items.size());
        number(count, 0, most, what);
        if (!m_out)
            items = ok() ? QList<Item>(count) : QList<Item>();
        for (Item &item : items) {
            each(item);
            if (!ok())
                return;
        }
    }

private:
    void refuse(const QString &why)
    {
        if (m_why.isEmpty())
            m_why = why;
    }

    QByteArray *m_out = nullptr;
    const QByteArray m_in;
    qsizetype m_at = 0;
    QString m_why;
};

void stencilFields(Fields &f, QRhiGraphicsPipeline::StencilOpState &state)
{
    using P = QRhiGraphicsPipeline;
    f.number(state.failOp, P::StencilZero, P::DecrementAndWrap, "stencil operation");
    f.number(state.depthFailOp, P::StencilZero, P::DecrementAndWrap, "stencil operation");
    f.number(state.passOp, P::StencilZero, P::DecrementAndWrap, "stencil operation");
    f.number(state.compareOp, P::Never, P::Always, "stencil comparison");
}

void meshFields(Fields &f, MeshStageInfo &info, const char *what)
{
    f.flag(info.valid, what);
    for (quint32 &size : info.localSize)
        f.word(size);
    f.word(info.maxVertices);
    f.word(info.maxPrimitives);
}

// The recipe's fields in the order of its bytes: the one list of them, for writing and for reading.
void recipeFields(Fields &f, PipelineRecipe &r)
{
    using P = QRhiGraphicsPipeline;
    f.number(r.kind, int(PipelineKind::Graphics), int(PipelineKind::Mesh), "kind");
    f.number(r.backend, int(QRhi::Null), int(QRhi::Metal), "backend");
    f.word(r.flags);
    f.list(r.stages, 8, "count of stages", [&f](RecipeStage &stage) {
        f.number(stage.type, 0, kMeshStage, "stage");
        f.number(stage.variant, int(QShader::StandardShader), int(QShader::HdrCapableFragmentShader), "shader variant");
        f.name(stage.code);
    });
    f.list(r.capabilities, 256, "count of capabilities", [&f](quint32 &capability) { f.word(capability); });
    f.list(r.bindings, 256, "count of bindings", [&f](RecipeBinding &b) {
        f.number(b.binding, 0, 0xffff, "binding");
        f.word(b.stages);
        f.number(b.type, int(QRhiShaderResourceBinding::UniformBuffer), int(QRhiShaderResourceBinding::BufferLoadStore),
                 "binding's type");
        f.number(b.count, 1, QRhiShaderResourceBinding::Data::MAX_TEX_SAMPLER_ARRAY_SIZE, "binding's array");
        f.flag(b.dynamicOffset, "dynamic offset");
    });
    if (r.kind == PipelineKind::Compute || !f.ok())
        return;
    f.number(r.topology, P::Triangles, P::Patches, "topology");
    f.number(r.cullMode, P::None, P::Back, "culling");
    f.number(r.frontFace, P::CCW, P::CW, "front face");
    f.list(r.blends, 8, "count of blends", [&f](P::TargetBlend &b) {
        int mask = b.colorWrite.toInt();
        f.number(mask, 0, 15, "colour mask");
        b.colorWrite = P::ColorMask::fromInt(mask);
        f.flag(b.enable, "blend");
        f.number(b.srcColor, P::Zero, P::OneMinusSrc1Alpha, "blend factor");
        f.number(b.dstColor, P::Zero, P::OneMinusSrc1Alpha, "blend factor");
        f.number(b.opColor, P::Add, P::Max, "blend operation");
        f.number(b.srcAlpha, P::Zero, P::OneMinusSrc1Alpha, "blend factor");
        f.number(b.dstAlpha, P::Zero, P::OneMinusSrc1Alpha, "blend factor");
        f.number(b.opAlpha, P::Add, P::Max, "blend operation");
    });
    f.flag(r.depthTest, "depth test");
    f.flag(r.depthWrite, "depth write");
    f.flag(r.depthClamp, "depth clamp");
    f.number(r.depthOp, P::Never, P::Always, "depth comparison");
    f.number(r.depthBias, -0x7fffffff, 0x7fffffff, "depth bias");
    f.real(r.slopeScaledDepthBias);
    f.flag(r.stencilTest, "stencil test");
    stencilFields(f, r.stencilFront);
    stencilFields(f, r.stencilBack);
    f.word(r.stencilReadMask);
    f.word(r.stencilWriteMask);
    f.number(r.sampleCount, 1, 64, "sample count");
    f.real(r.lineWidth);
    f.number(r.patchControlPointCount, 0, 32, "patch");
    f.number(r.polygonMode, P::Fill, P::Line, "polygon mode");
    QList<QRhiVertexInputBinding> streams(r.input.cbeginBindings(), r.input.cendBindings());
    QList<QRhiVertexInputAttribute> attributes(r.input.cbeginAttributes(), r.input.cendAttributes());
    f.list(streams, 32, "count of vertex streams", [&f](QRhiVertexInputBinding &b) {
        quint32 stride = b.stride(), step = b.instanceStepRate();
        QRhiVertexInputBinding::Classification each = b.classification();
        f.word(stride);
        f.number(each, QRhiVertexInputBinding::PerVertex, QRhiVertexInputBinding::PerInstance, "vertex stream");
        f.word(step);
        b = QRhiVertexInputBinding(stride, each, step);
    });
    f.list(attributes, 64, "count of vertex attributes", [&f](QRhiVertexInputAttribute &a) {
        int binding = a.binding(), location = a.location(), slice = a.matrixSlice();
        quint32 offset = a.offset();
        QRhiVertexInputAttribute::Format format = a.format();
        f.number(binding, 0, 31, "vertex attribute");
        f.number(location, 0, 63, "vertex attribute");
        f.number(format, QRhiVertexInputAttribute::Float4, QRhiVertexInputAttribute::SShort, "vertex attribute");
        f.word(offset);
        f.number(slice, -1, 15, "vertex attribute");
        a = QRhiVertexInputAttribute(binding, location, format, offset, slice);
    });
    r.input.setBindings(streams.cbegin(), streams.cend());
    r.input.setAttributes(attributes.cbegin(), attributes.cend());
    f.list(r.renderPass, 512, "render pass", [&f](quint32 &word) { f.word(word); });
    if (r.kind == PipelineKind::Mesh) {
        meshFields(f, r.mesh, "mesh stage");
        meshFields(f, r.task, "task stage");
        r.task.task = r.task.valid;
    }
}

// ----------------------------------------------------------------------------------------------- of a pipeline

// The binding's data: QRhiShaderResourceBinding holds one Data and nothing else, and Qt gives no public reader of the
// dynamic-offset flag (serializedLayoutDescription leaves it out; Vulkan's descriptor type depends on it).
static_assert(std::is_standard_layout_v<QRhiShaderResourceBinding>);
static_assert(sizeof(QRhiShaderResourceBinding) == sizeof(QRhiShaderResourceBinding::Data));
const QRhiShaderResourceBinding::Data &bindingData(const QRhiShaderResourceBinding &binding)
{
    return *reinterpret_cast<const QRhiShaderResourceBinding::Data *>(&binding);
}

bool recipeBindings(const QRhiShaderResourceBindings *set, PipelineRecipe *recipe)
{
    if (!set) {
        recipe->why = QStringLiteral("no binding set");
        return false;
    }
    for (auto it = set->cbeginBindings(); it != set->cendBindings(); ++it) {
        const QRhiShaderResourceBinding::Data &d = bindingData(*it);
        RecipeBinding b;
        b.binding = d.binding;
        b.stages = quint32(d.stage.toInt());
        b.type = int(d.type);
        b.count = d.arraySize();
        b.dynamicOffset = d.type == QRhiShaderResourceBinding::UniformBuffer && d.u.ubuf.hasDynamicOffset;
        if (b.count < 1 || b.count > QRhiShaderResourceBinding::Data::MAX_TEX_SAMPLER_ARRAY_SIZE) {
            recipe->why = QStringLiteral("binding %1: an array of %2").arg(b.binding).arg(b.count);
            return false;
        }
        recipe->bindings.append(b);
    }
    // The order a set declares them in is nothing to the driver: Qt sorts them too.
    std::sort(recipe->bindings.begin(), recipe->bindings.end(),
              [](const RecipeBinding &a, const RecipeBinding &b) { return a.binding < b.binding; });
    return true;
}

RecipeStage recipeStage(const QRhiShaderStage &stage)
{
    RecipeStage out;
    out.type = int(stage.type());
    out.variant = stage.shaderVariant();
    out.shader = stage.shader();
    return out;
}

// ---------------------------------------------------------------------------------------------- read from the bytes

constexpr quint32 stageBit(int type)
{
    return 1u << type;                       // a binding's stages are the same bits (mesh_shader_pass.cpp)
}
constexpr quint32 kFragmentBit = stageBit(QRhiShaderStage::Fragment);
constexpr quint32 kComputeBit = stageBit(QRhiShaderStage::Compute);
constexpr quint32 kTessellationBits = stageBit(QRhiShaderStage::TessellationControl)
    | stageBit(QRhiShaderStage::TessellationEvaluation);

// The stages a pipeline of this kind may have, and those it must.
struct KindStages
{
    quint32 may;
    quint32 must;
};
KindStages kindStages(PipelineKind kind)
{
    constexpr quint32 vertex = stageBit(QRhiShaderStage::Vertex), mesh = stageBit(kMeshStage);
    switch (kind) {
    case PipelineKind::Compute: return { kComputeBit, kComputeBit };
    case PipelineKind::Mesh: return { stageBit(kTaskStage) | mesh | kFragmentBit, mesh }; // depth alone: no fragment
    default: break;
    }
    return { vertex | kTessellationBits | stageBit(QRhiShaderStage::Geometry) | kFragmentBit, vertex | kFragmentBit };
}

// Each value alone is one that a pipeline has. Why none is made of them together; empty: one is.
QString unlikeAPipeline(const PipelineRecipe &r)
{
    const KindStages kind = kindStages(r.kind);
    quint32 stages = 0;
    for (const RecipeStage &stage : r.stages) {
        if (!(kind.may & stageBit(stage.type)))
            return QStringLiteral("stage %1, which its kind has not").arg(stage.type);
        if (stages & stageBit(stage.type))
            return QStringLiteral("stage %1 twice").arg(stage.type);
        stages |= stageBit(stage.type);
    }
    if ((stages & kind.must) != kind.must)
        return QStringLiteral("a stage is missing");
    int last = -1;
    for (const RecipeBinding &b : r.bindings) {
        if (b.binding <= last)
            return QStringLiteral("binding %1 twice, or out of its order").arg(b.binding);
        if (b.stages & ~kind.may)
            return QStringLiteral("binding %1 is for a stage its kind has not").arg(b.binding);
        last = b.binding;
    }
    if (r.kind == PipelineKind::Compute)
        return {};
    const quint32 tessellation = stages & kTessellationBits;
    if ((r.topology == QRhiGraphicsPipeline::Patches) != (tessellation == kTessellationBits)
        || (tessellation && (tessellation != kTessellationBits || r.patchControlPointCount < 1)))
        return QStringLiteral("patches without their two stages, or those without patches");
    if (r.kind == PipelineKind::Mesh && (!r.mesh.valid || r.task.valid != bool(stages & stageBit(kTaskStage))))
        return QStringLiteral("a mesh or task stage without its limits, or limits without their stage");
    const auto writes = [](const QRhiGraphicsPipeline::TargetBlend &b) { return b.colorWrite.toInt() != 0; };
    const bool colours = std::any_of(r.blends.cbegin(), r.blends.cend(), writes);
    if (!(stages & kFragmentBit) && colours)
        return QStringLiteral("colours written without a fragment stage");
    const qsizetype streams = std::distance(r.input.cbeginBindings(), r.input.cendBindings());
    quint64 locations = 0;                   // 0 to 63 (recipeFields)
    for (auto it = r.input.cbeginAttributes(); it != r.input.cendAttributes(); ++it) {
        const quint64 location = quint64(1) << it->location();
        if (it->binding() >= streams || (locations & location))
            return QStringLiteral("a vertex attribute without a stream, or two in one place");
        locations |= location;
    }
    // Qt's serialized form of a Vulkan render pass has the count of its colours second (pipeline_prime.cpp), and Qt
    // gives a pipeline without a blend one.
    if (r.backend == int(QRhi::Vulkan) && r.renderPass.size() > 1
        && r.renderPass.at(1) > quint32(qMax<qsizetype>(1, r.blends.size())))
        return QStringLiteral("fewer blends than its render pass has colours");
    return {};
}

// A stage's number in SPIR-V: the first six are QRhi's.
quint32 executionModel(int stage)
{
    return stage == kTaskStage ? 5364u : stage == kMeshStage ? 5365u : quint32(stage);
}

// Whether the code found for `stage` is what the recipe says of it: an entry point of its kind, and for a mesh or task
// stage the limits. False with the difference.
bool codeAgrees(PipelineRecipe *recipe, const RecipeStage &stage, const ShaderCode &code, const QByteArray &spirv,
                QString *why)
{
    if (!code.mains.contains(executionModel(stage.type))) {
        *why = QStringLiteral("the code %1 has no entry point main for stage %2")
                   .arg(QString::fromLatin1(stage.code.toHex())).arg(stage.type);
        return false;
    }
    const bool task = stage.type == kTaskStage;
    if (!task && stage.type != kMeshStage)
        return true;
    MeshStageInfo &said = task ? recipe->task : recipe->mesh;
    MeshStageInfo read;
    if (!readMeshStage(spirv, task, &read, why))
        return false;
    if (!std::equal(std::begin(read.localSize), std::end(read.localSize), std::begin(said.localSize))
        || read.maxVertices != said.maxVertices || read.maxPrimitives != said.maxPrimitives) {
        *why = QStringLiteral("its %1 stage's limits are not those of the code it names")
                   .arg(task ? QStringLiteral("task") : QStringLiteral("mesh"));
        return false;
    }
    said = read;
    return true;
}

QJsonArray capabilitiesJson(const QList<quint32> &capabilities)
{
    QJsonArray out;
    for (const quint32 capability : capabilities)
        out.append(double(capability));
    return out;
}

} // namespace

PipelineRecipe pipelineRecipe(const QRhiGraphicsPipeline *p)
{
    PipelineRecipe r;
    r.backend = int(p->rhi()->backend());
    r.flags = quint32(p->flags().toInt());
    r.topology = p->topology();
    r.cullMode = p->cullMode();
    r.frontFace = p->frontFace();
    for (auto it = p->cbeginTargetBlends(); it != p->cendTargetBlends(); ++it)
        r.blends.append(*it);
    r.depthTest = p->hasDepthTest();
    r.depthWrite = p->hasDepthWrite();
    r.depthClamp = p->hasDepthClamp();
    r.depthOp = p->depthOp();
    r.depthBias = p->depthBias();
    r.slopeScaledDepthBias = p->slopeScaledDepthBias();
    r.stencilTest = p->hasStencilTest();
    r.stencilFront = p->stencilFront();
    r.stencilBack = p->stencilBack();
    r.stencilReadMask = p->stencilReadMask();
    r.stencilWriteMask = p->stencilWriteMask();
    r.sampleCount = p->sampleCount();
    r.lineWidth = p->lineWidth();
    r.patchControlPointCount = p->patchControlPointCount();
    r.polygonMode = p->polygonMode();
    for (auto it = p->cbeginShaderStages(); it != p->cendShaderStages(); ++it)
        r.stages.append(recipeStage(*it));
    r.input = p->vertexInputLayout();
    if (p->multiViewCount() >= 2) {
        r.why = QStringLiteral("a multiview pipeline");
        return r;
    }
    const QRhiRenderPassDescriptor *pass = p->renderPassDescriptor();
    if (!pass) {
        r.why = QStringLiteral("no render pass");
        return r;
    }
    const QVector<quint32> format = pass->serializedFormat();
    r.renderPass = QList<quint32>(format.cbegin(), format.cend());
    if (!recipeBindings(p->shaderResourceBindings(), &r))
        return r;
    keyRecipe(&r);
    r.usable = true;
    return r;
}

PipelineRecipe pipelineRecipe(const QRhiComputePipeline *p)
{
    PipelineRecipe r;
    r.kind = PipelineKind::Compute;
    r.backend = int(p->rhi()->backend());
    r.flags = quint32(p->flags().toInt());
    r.stages.append(recipeStage(p->shaderStage()));
    if (!recipeBindings(p->shaderResourceBindings(), &r))
        return r;
    keyRecipe(&r);
    r.usable = true;
    return r;
}

void configurePipeline(const PipelineRecipe &r, QRhiGraphicsPipeline *p)
{
    p->setFlags(QRhiGraphicsPipeline::Flags::fromInt(int(r.flags)));
    p->setTopology(r.topology);
    p->setCullMode(r.cullMode);
    p->setFrontFace(r.frontFace);
    p->setTargetBlends(r.blends.cbegin(), r.blends.cend());
    p->setDepthTest(r.depthTest);
    p->setDepthWrite(r.depthWrite);
    p->setDepthClamp(r.depthClamp);
    p->setDepthOp(r.depthOp);
    p->setDepthBias(r.depthBias);
    p->setSlopeScaledDepthBias(r.slopeScaledDepthBias);
    p->setStencilTest(r.stencilTest);
    p->setStencilFront(r.stencilFront);
    p->setStencilBack(r.stencilBack);
    p->setStencilReadMask(r.stencilReadMask);
    p->setStencilWriteMask(r.stencilWriteMask);
    p->setSampleCount(r.sampleCount);
    p->setLineWidth(r.lineWidth);
    p->setPatchControlPointCount(r.patchControlPointCount);
    p->setPolygonMode(r.polygonMode);
    QList<QRhiShaderStage> stages;
    for (const RecipeStage &stage : r.stages)
        stages.append(QRhiShaderStage(QRhiShaderStage::Type(stage.type), stage.shader, stage.variant));
    p->setShaderStages(stages.cbegin(), stages.cend());
    p->setVertexInputLayout(r.input);
}

void configurePipeline(const PipelineRecipe &r, QRhiComputePipeline *p)
{
    p->setFlags(QRhiComputePipeline::Flags::fromInt(int(r.flags)));
    const RecipeStage &stage = r.stages.constFirst();
    p->setShaderStage(QRhiShaderStage(QRhiShaderStage::Type(stage.type), stage.shader, stage.variant));
}

void keyRecipe(PipelineRecipe *recipe)
{
    recipe->key = 0;
    for (const RecipeStage &stage : std::as_const(recipe->stages))
        recipe->key = stage.spirv.isEmpty() ? qHash(stage.shader, recipe->key) : qHash(stage.spirv, recipe->key);
}

QByteArray recipeBytes(const PipelineRecipe &recipe)
{
    PipelineRecipe r = recipe;               // named and written; the lists are shared until then
    if (!r.usable || !nameStages(&r))
        return {};
    QByteArray out;
    out.reserve(1024);
    Fields f(&out);
    quint32 magic = kRecipeMagic, form = kRecipeForm;
    f.word(magic);
    f.word(form);
    recipeFields(f, r);
    return out;
}

QByteArray recipeKey(const QByteArray &bytes)
{
    return bytes.isEmpty() ? QByteArray() : QCryptographicHash::hash(bytes, QCryptographicHash::Blake2b_256);
}

bool readRecipe(const QByteArray &bytes, PipelineRecipe *out, QString *why)
{
    Fields f(bytes);
    quint32 magic = 0, form = 0;
    f.word(magic);
    f.word(form);
    if (magic != kRecipeMagic || form != kRecipeForm) {
        *why = magic == kRecipeMagic ? QStringLiteral("a recipe of form %1, and this core reads form %2")
                                           .arg(form).arg(kRecipeForm)
                                     : QStringLiteral("no recipe");
        return false;
    }
    PipelineRecipe r;
    recipeFields(f, r);
    if (!f.ok() || !f.atEnd()) {
        *why = QStringLiteral("a recipe that does not read: %1")
                   .arg(f.ok() ? QStringLiteral("something follows it") : f.why());
        return false;
    }
    const QString unlike = unlikeAPipeline(r);
    if (!unlike.isEmpty()) {
        *why = QStringLiteral("a recipe no pipeline is made like: %1").arg(unlike);
        return false;
    }
    r.foreign = true;
    r.usable = true;
    *out = r;
    return true;
}

QJsonObject recipeJson(const PipelineRecipe &recipe)
{
    static const char *const kinds[] = { "graphics", "compute", "mesh" };
    static const char *const stages[] = { "vertex", "tessellation_control", "tessellation_evaluation", "geometry",
                                          "fragment", "compute", "task", "mesh" };
    PipelineRecipe r = recipe;
    nameStages(&r);
    QJsonArray shaders;
    for (const RecipeStage &stage : std::as_const(r.stages))
        shaders.append(QJsonObject { { QStringLiteral("stage"), QLatin1String(stages[stage.type]) },
                                     { QStringLiteral("code"), QString::fromLatin1(stage.code.toHex()) } });
    QJsonObject out { { QStringLiteral("form"), double(kRecipeForm) },
                      { QStringLiteral("kind"), QLatin1String(kinds[int(r.kind)]) },
                      { QStringLiteral("backend"), r.backend == int(QRhi::Vulkan) ? QStringLiteral("vulkan")
                            : r.backend == int(QRhi::OpenGLES2)                   ? QStringLiteral("opengl")
                                                                 : QString::number(r.backend) },
                      { QStringLiteral("shaders"), shaders },
                      { QStringLiteral("capabilities"), capabilitiesJson(r.capabilities) } };
    if (r.kind == PipelineKind::Compute)
        return out;
    out.insert(QStringLiteral("samples"), r.sampleCount);
    out.insert(QStringLiteral("shading_rate"), (r.flags & quint32(QRhiGraphicsPipeline::UsesShadingRate)) != 0);
    if (r.mesh.valid)
        out.insert(QStringLiteral("mesh"), r.mesh.toJson());
    if (r.task.valid)
        out.insert(QStringLiteral("task"), r.task.toJson());
    return out;
}

// The core's own shaders by the name of their code, unpacked once, at the first list that asks.
static const QHash<QByteArray, qsizetype> &coreShadersByCode()
{
    static const QHash<QByteArray, qsizetype> &table = *[] {
        auto *made = new QHash<QByteArray, qsizetype>;
        for (qsizetype i = 0; i < qsizetype(std::size(kCoreShaderFiles)); ++i) {
            const CoreShaderFile &file = kCoreShaderFiles[i];
            made->insert(shaderCode(spirvOf(shaderFrom(file.data, file.size), QShader::StandardShader)).name, i);
        }
        return made;
    }();
    return table;
}

bool supplyRecipe(PipelineRecipe *recipe, const QList<QByteArray> &packs, QString *why)
{
    struct Pack { QShader shader; QByteArray spirv; };
    QHash<QByteArray, Pack> given;
    for (const QByteArray &bytes : packs) {
        Pack pack;
        pack.spirv = packCode(bytes, &pack.shader);
        given.insert(shaderCode(pack.spirv).name, pack);
    }
    QList<quint32> capabilities;
    for (RecipeStage &stage : recipe->stages) {
        Pack pack = given.value(stage.code);
        if (pack.spirv.isEmpty()) {
            const qsizetype own = coreShadersByCode().value(stage.code, -1);
            if (own < 0) {
                *why = QStringLiteral("no pack and none of the core's shaders holds the code %1")
                           .arg(QString::fromLatin1(stage.code.toHex()));
                return false;
            }
            pack.shader = shaderFrom(kCoreShaderFiles[own].data, kCoreShaderFiles[own].size);
            pack.spirv = spirvOf(pack.shader, QShader::StandardShader);
        }
        const ShaderCode code = shaderCode(pack.spirv);
        if (!codeAgrees(recipe, stage, code, pack.spirv, why))
            return false;
        for (const quint32 capability : code.capabilities) {
            if (!capabilities.contains(capability))
                capabilities.append(capability);
        }
        if (recipe->kind == PipelineKind::Mesh) {
            stage.spirv = pack.spirv;
        } else if (pack.shader.isValid() && spirvOf(pack.shader, stage.variant) == pack.spirv) {
            stage.shader = pack.shader;
        } else {
            *why = QStringLiteral("the code %1 came without its pack").arg(QString::fromLatin1(stage.code.toHex()));
            return false;
        }
    }
    std::sort(capabilities.begin(), capabilities.end());
    if (capabilities != recipe->capabilities) {
        *why = QStringLiteral("its shaders ask for other SPIR-V capabilities than it says");
        return false;
    }
    keyRecipe(recipe);
    return true;
}

bool recipeFits(QRhi *rhi, const PipelineRecipe &r, QString *why)
{
    if (r.backend != int(rhi->backend())) {
        *why = QStringLiteral("a recipe of another graphics API");
        return false;
    }
    QJsonObject facts;
    if (rhi->backend() == QRhi::Vulkan) {
        const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
        if (handles)
            facts = vulkanDeviceFacts(quint64(reinterpret_cast<quintptr>(handles->dev)));
        const QJsonArray held = facts.value(QLatin1String("spirv_capabilities")).toArray();
        for (const quint32 capability : r.capabilities) {
            if (!held.contains(QJsonValue(double(capability)))) {
                *why = QStringLiteral("a shader asks for the SPIR-V capability %1, which this device does not give")
                           .arg(capability);
                return false;
            }
        }
    }
    if (r.kind == PipelineKind::Compute) {
        if (rhi->isFeatureSupported(QRhi::Compute))
            return true;
        *why = QStringLiteral("this device computes nothing");
        return false;
    }
    if (!supportedSampleCounts(rhi).contains(r.sampleCount)) {
        *why = QStringLiteral("%1 samples, which this device does not draw").arg(r.sampleCount);
        return false;
    }
    using P = QRhiGraphicsPipeline;
    const auto same = [&r](const P::TargetBlend &b) {
        const P::TargetBlend &a = r.blends.constFirst();
        return a.colorWrite == b.colorWrite && a.enable == b.enable && a.srcColor == b.srcColor
            && a.dstColor == b.dstColor && a.opColor == b.opColor && a.srcAlpha == b.srcAlpha
            && a.dstAlpha == b.dstAlpha && a.opAlpha == b.opAlpha;
    };
    const bool blendsDiffer = !std::all_of(r.blends.cbegin(), r.blends.cend(), same);
    bool steps = false;
    for (auto it = r.input.cbeginBindings(); it != r.input.cendBindings(); ++it)
        steps = steps || it->instanceStepRate() != 1;
    const struct { bool asked; bool given; const char *what; } asks[] = {
        { (r.flags & quint32(P::UsesShadingRate)) != 0, rhi->isFeatureSupported(QRhi::VariableRateShading),
          "a shading rate" },
        { blendsDiffer, facts.value(QLatin1String("independent_blend")).toBool(true), "a blend for each attachment" },
        { r.depthClamp, rhi->isFeatureSupported(QRhi::DepthClamp), "clamped depth" },
        { r.polygonMode == P::Line, rhi->isFeatureSupported(QRhi::NonFillPolygonMode), "outlined triangles" },
        { r.lineWidth != 1.0f, rhi->isFeatureSupported(QRhi::WideLines), "wide lines" },
        { r.topology == P::TriangleFan, rhi->isFeatureSupported(QRhi::TriangleFanTopology), "triangle fans" },
        { steps, rhi->isFeatureSupported(QRhi::CustomInstanceStepRate), "an instance step rate" },
    };
    for (const auto &ask : asks) {
        if (ask.asked && !ask.given) {
            *why = QStringLiteral("%1, which this device does not give").arg(QLatin1String(ask.what));
            return false;
        }
    }
    return r.kind != PipelineKind::Mesh || meshStagesFit(rhi, r.mesh, r.task, why);
}

QJsonObject pipelineHeadJson(quint64 device)
{
    const QJsonObject facts = vulkanDeviceFacts(device);
    if (facts.isEmpty())
        return {};
    QJsonObject head { { QStringLiteral("backend"), QStringLiteral("vulkan") },
                       { QStringLiteral("qt"), QString::fromLatin1(qVersion()) },
                       { QStringLiteral("recipe_form"), double(kRecipeForm) } };
    for (const char *const name : { "device_name", "vendor_id", "device_id", "driver_version", "pipeline_cache_uuid" })
        head.insert(QLatin1String(name), facts.value(QLatin1String(name)));
    return head;
}

QByteArray packCodeName(const QByteArray &pack)
{
    QShader shader;
    return shaderCode(packCode(pack, &shader)).name;
}

QJsonObject coreShaderNames()
{
    QJsonObject out;
    for (const CoreShaderFile &file : kCoreShaderFiles) {
        const QByteArray pack = QByteArray::fromRawData(reinterpret_cast<const char *>(file.data), file.size);
        out.insert(QLatin1String(file.name), QString::fromLatin1(packCodeName(pack).toHex()));
    }
    return out;
}

int shaderCodesHashed()
{
    QMutexLocker lock(&codesMutex());
    return int(codes().size());
}

} // namespace srpss_core
