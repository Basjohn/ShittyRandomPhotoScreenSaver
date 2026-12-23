#include "pipeline_prime.h"

#include "gl_sampler_state.h"
#include "rhi_owned.h"

#include "job_service.h"
#include "vulkan_context.h"

#include <rhi/qrhi.h>
#include <rhi/qrhi_platform.h>
#include <rhi/qshader.h>

#include <QtCore/QElapsedTimer>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QHash>
#include <QtCore/QRandomGenerator>
#include <QtGui/QVulkanInstance>

#include <algorithm>
#include <cstring>
#include <memory>
#include <type_traits>

#include <vulkan/vulkan.h>

namespace srpss_core {

namespace {

// SPIR-V opcodes the salt reads (the specification's numbers).
constexpr quint32 kOpSourceContinued = 2;
constexpr quint32 kOpSource = 3;
constexpr quint32 kOpSourceExtension = 4;
constexpr quint32 kOpString = 7;
constexpr quint32 kOpExtension = 10;
constexpr quint32 kOpExtInstImport = 11;
constexpr quint32 kOpMemoryModel = 14;
constexpr quint32 kOpEntryPoint = 15;
constexpr quint32 kOpExecutionMode = 16;
constexpr quint32 kOpCapability = 17;
constexpr quint32 kOpTypeFloat = 22;
constexpr quint32 kOpConstant = 43;
constexpr quint32 kOpExecutionModeId = 331;
constexpr quint32 kSpirvMagic = 0x07230203u;

// One SPIR-V module salted: the generator word, an OpSourceExtension "srpss-prime-salt-<salt>" placed where the debug
// section's first part ends, and the low mantissa bit of every 32-bit float constant flipped when `salt` is odd (and
// the next bit when it is even). Empty when the module does not read as SPIR-V.
QByteArray saltedSpirv(const QByteArray &spirv, quint32 salt, int *floats)
{
    if (spirv.size() < 20 || spirv.size() % 4)
        return {};
    // Qt's containers only: the core imports nothing from the STL DLL (the import check's rule).
    QList<quint32> words(spirv.size() / 4);
    std::memcpy(words.data(), spirv.constData(), size_t(spirv.size()));
    if (words[0] != kSpirvMagic)
        return {};
    words[2] = salt;
    // The float types' result ids, then their 32-bit constants.
    QList<quint32> floatTypes;
    qsizetype insertAt = 0;
    for (qsizetype at = 5; at < words.size();) {
        const quint32 count = words[at] >> 16;
        const quint32 op = words[at] & 0xffffu;
        if (count == 0 || at + qsizetype(count) > words.size())
            return {};
        if (op == kOpTypeFloat && count >= 3 && words[at + 2] == 32)
            floatTypes.append(words[at + 1]);
        if (op == kOpConstant && count == 4 && floatTypes.contains(words[at + 1])) {
            words[at + 3] ^= (salt & 1u) ? 1u : 2u;
            ++*floats;
        }
        const bool head = op == kOpCapability || op == kOpExtension || op == kOpExtInstImport || op == kOpMemoryModel
            || op == kOpEntryPoint || op == kOpExecutionMode || op == kOpExecutionModeId || op == kOpString
            || op == kOpSourceExtension || op == kOpSource || op == kOpSourceContinued;
        if (!head && insertAt == 0)
            insertAt = at;
        at += count;
    }
    if (insertAt == 0)
        return {};
    // OpSourceExtension: one word of opcode and count, then the nul-terminated string padded to whole words.
    QByteArray text = QByteArrayLiteral("srpss-prime-salt-") + QByteArray::number(salt);
    text.append('\0');
    while (text.size() % 4)
        text.append('\0');
    QList<quint32> extension(1 + text.size() / 4);
    extension[0] = (quint32(extension.size()) << 16) | kOpSourceExtension;
    std::memcpy(extension.data() + 1, text.constData(), size_t(text.size()));
    QList<quint32> out = words.mid(0, insertAt);
    out.append(extension);
    out.append(words.mid(insertAt));
    return QByteArray(reinterpret_cast<const char *>(out.constData()), out.size() * 4);
}

QShader saltedShader(const QShader &shader, quint32 salt, int *modules, int *floats)
{
    QShader out = shader;
    for (const QShaderKey &key : shader.availableShaders()) {
        if (key.source() != QShader::SpirvShader)
            continue;
        QShaderCode code = shader.shader(key);
        const QByteArray salted = saltedSpirv(code.shader(), salt, floats);
        if (salted.isEmpty())
            continue;
        code.setShader(salted);
        out.setShader(key, code);
        ++*modules;
    }
    return out;
}

QString typeName(QShaderDescription::VariableType type)
{
    switch (type) {
    case QShaderDescription::Float: return QStringLiteral("float");
    case QShaderDescription::Vec2: return QStringLiteral("vec2");
    case QShaderDescription::Vec3: return QStringLiteral("vec3");
    case QShaderDescription::Vec4: return QStringLiteral("vec4");
    case QShaderDescription::Int: return QStringLiteral("int");
    case QShaderDescription::Int2: return QStringLiteral("ivec2");
    case QShaderDescription::Int3: return QStringLiteral("ivec3");
    case QShaderDescription::Int4: return QStringLiteral("ivec4");
    case QShaderDescription::Uint: return QStringLiteral("uint");
    case QShaderDescription::Uint2: return QStringLiteral("uvec2");
    case QShaderDescription::Uint3: return QStringLiteral("uvec3");
    case QShaderDescription::Uint4: return QStringLiteral("uvec4");
    case QShaderDescription::Sampler2D: return QStringLiteral("sampler2D");
    case QShaderDescription::Sampler3D: return QStringLiteral("sampler3D");
    case QShaderDescription::SamplerCube: return QStringLiteral("samplerCube");
    case QShaderDescription::Sampler2DArray: return QStringLiteral("sampler2DArray");
    default: return QStringLiteral("type %1").arg(int(type));
    }
}

bool vertexFormat(QShaderDescription::VariableType type, QRhiVertexInputAttribute::Format *format, quint32 *bytes)
{
    using F = QRhiVertexInputAttribute::Format;
    switch (type) {
    case QShaderDescription::Float: *format = F::Float; *bytes = 4; return true;
    case QShaderDescription::Vec2: *format = F::Float2; *bytes = 8; return true;
    case QShaderDescription::Vec3: *format = F::Float3; *bytes = 12; return true;
    case QShaderDescription::Vec4: *format = F::Float4; *bytes = 16; return true;
    case QShaderDescription::Int: *format = F::SInt; *bytes = 4; return true;
    case QShaderDescription::Int2: *format = F::SInt2; *bytes = 8; return true;
    case QShaderDescription::Int3: *format = F::SInt3; *bytes = 12; return true;
    case QShaderDescription::Int4: *format = F::SInt4; *bytes = 16; return true;
    case QShaderDescription::Uint: *format = F::UInt; *bytes = 4; return true;
    case QShaderDescription::Uint2: *format = F::UInt2; *bytes = 8; return true;
    case QShaderDescription::Uint3: *format = F::UInt3; *bytes = 12; return true;
    case QShaderDescription::Uint4: *format = F::UInt4; *bytes = 16; return true;
    default: return false;
    }
}

// The pipeline's surroundings on one QRhi: the render target and pass, the binding set over stand-ins, the vertex
// layout. Built once per QRhi; every pipeline of the probe on that QRhi uses them.
struct Surroundings
{
    QList<QRhiResource *> owned;
    QRhiRenderPassDescriptor *renderPass = nullptr;
    QRhiShaderResourceBindings *bindings = nullptr;
    QRhiVertexInputLayout input;
    int colourOutputs = 0;

    template <typename T>
    T *own(T *resource)
    {
        owned.append(resource);
        return resource;
    }
    // In reverse order of creation (the caller's pipelines are gone first).
    void release()
    {
        while (!owned.isEmpty())
            delete owned.takeLast();
    }
    ~Surroundings() { release(); }
};

bool buildSurroundings(QRhi *rhi, const QShader &vertex, const QShader &fragment, QRhiTexture::Format format,
                       int samples, Surroundings *s, QString *error)
{
    const QSize size(64, 64);
    const QShaderDescription fd = fragment.description();
    const QShaderDescription vd = vertex.description();
    s->colourOutputs = int(fd.outputVariables().size());
    if (s->colourOutputs < 1) {
        *error = QStringLiteral("the fragment stage has no output");
        return false;
    }
    QList<QRhiColorAttachment> colours;
    for (int i = 0; i < s->colourOutputs; ++i) {
        QRhiTexture *texture = s->own(rhi->newTexture(format, size, samples, QRhiTexture::RenderTarget));
        if (!createTexture(texture)) {                   // a multisampled one without sampler state (gl_sampler_state.h)
            *error = QStringLiteral("a colour attachment could not be created");
            return false;
        }
        colours.append(QRhiColorAttachment(texture));
    }
    QRhiRenderBuffer *depth = s->own(rhi->newRenderBuffer(QRhiRenderBuffer::DepthStencil, size, samples));
    if (!depth->create()) {
        *error = QStringLiteral("the depth attachment could not be created");
        return false;
    }
    QRhiTextureRenderTargetDescription description;
    description.setColorAttachments(colours.cbegin(), colours.cend());
    description.setDepthStencilBuffer(depth);
    QRhiTextureRenderTarget *target = s->own(rhi->newTextureRenderTarget(description));
    s->renderPass = s->own(target->newCompatibleRenderPassDescriptor());
    target->setRenderPassDescriptor(s->renderPass);
    if (!target->create()) {
        *error = QStringLiteral("the render target could not be created");
        return false;
    }

    // One binding per number, its stages merged from both descriptions.
    struct Entry
    {
        QRhiShaderResourceBinding::StageFlags stages;
        int kind = 0; // 1 uniform block, 2 sampled texture, 3 storage block
        int size = 0;
        QShaderDescription::VariableType type = QShaderDescription::Unknown;
        int count = 1;
    };
    QHash<int, Entry> entries; // never QMap: Qt 6's QMap is std::map (the core imports no STL DLL)
    auto collect = [&](const QShaderDescription &d, QRhiShaderResourceBinding::StageFlag stage) {
        for (const auto &block : d.uniformBlocks()) {
            Entry &e = entries[block.binding];
            e.stages |= stage;
            e.kind = 1;
            e.size = qMax(e.size, block.size);
        }
        for (const auto &sampler : d.combinedImageSamplers()) {
            Entry &e = entries[sampler.binding];
            e.stages |= stage;
            e.kind = 2;
            e.type = sampler.type;
            e.count = sampler.arrayDims.isEmpty() ? 1 : qMax(1, sampler.arrayDims.first());
        }
        for (const auto &block : d.storageBlocks()) {
            Entry &e = entries[block.binding];
            e.stages |= stage;
            e.kind = 3;
            e.size = qMax(e.size, qMax(block.knownSize, 256));
        }
        return d.storageImages().isEmpty() && d.separateImages().isEmpty() && d.separateSamplers().isEmpty();
    };
    if (!collect(vd, QRhiShaderResourceBinding::VertexStage) || !collect(fd, QRhiShaderResourceBinding::FragmentStage)) {
        *error = QStringLiteral("a stage uses storage images or separate images or samplers (not laid out here)");
        return false;
    }
    QRhiSampler *sampler = s->own(rhi->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::None,
                                                  QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
    if (!sampler->create()) {
        *error = QStringLiteral("the stand-in sampler could not be created");
        return false;
    }
    QList<QRhiShaderResourceBinding> bindings;
    // An array binding's entries, kept while the set is made (the binding reads them at create()).
    QList<QList<QRhiShaderResourceBinding::TextureAndSampler>> arrays;
    QList<int> numbers = entries.keys();
    std::sort(numbers.begin(), numbers.end());
    for (const int number : numbers) {
        const Entry e = entries.value(number);
        if (e.kind == 1) {
            const int bytes = (qMax(e.size, 16) + 255) / 256 * 256;
            QRhiBuffer *buffer = s->own(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, bytes));
            if (!buffer->create()) {
                *error = QStringLiteral("a stand-in uniform buffer could not be created");
                return false;
            }
            bindings.append(QRhiShaderResourceBinding::uniformBuffer(number, e.stages, buffer));
        } else if (e.kind == 3) {
            QRhiBuffer *buffer = s->own(rhi->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::StorageBuffer, e.size));
            if (!buffer->create()) {
                *error = QStringLiteral("a stand-in storage buffer could not be created");
                return false;
            }
            bindings.append(QRhiShaderResourceBinding::bufferLoadStore(number, e.stages, buffer));
        } else {
            QRhiTexture::Flags flags;
            const QSize side(1, 1);
            if (e.type == QShaderDescription::SamplerCube) {
                flags |= QRhiTexture::CubeMap;
            } else if (e.type == QShaderDescription::Sampler3D) {
                flags |= QRhiTexture::ThreeDimensional;
            } else if (e.type == QShaderDescription::Sampler2DArray) {
                flags |= QRhiTexture::TextureArray;
            } else if (e.type != QShaderDescription::Sampler2D) {
                *error = QStringLiteral("binding %1: %2 is not laid out here").arg(number).arg(typeName(e.type));
                return false;
            }
            QRhiTexture *texture = flags.testFlag(QRhiTexture::ThreeDimensional)
                ? rhi->newTexture(QRhiTexture::RGBA8, 1, 1, 1, 1, flags)
                : flags.testFlag(QRhiTexture::TextureArray) ? rhi->newTextureArray(QRhiTexture::RGBA8, 1, side, 1, flags)
                                                            : rhi->newTexture(QRhiTexture::RGBA8, side, 1, flags);
            s->own(texture);
            if (!texture->create()) {
                *error = QStringLiteral("a stand-in texture could not be created");
                return false;
            }
            if (e.count == 1) {
                bindings.append(QRhiShaderResourceBinding::sampledTexture(number, e.stages, texture, sampler));
            } else {
                arrays.append(QList<QRhiShaderResourceBinding::TextureAndSampler>(
                    e.count, QRhiShaderResourceBinding::TextureAndSampler{ texture, sampler }));
                bindings.append(QRhiShaderResourceBinding::sampledTextures(number, e.stages, e.count,
                                                                           arrays.last().constData()));
            }
        }
    }
    s->bindings = s->own(rhi->newShaderResourceBindings());
    s->bindings->setBindings(bindings.cbegin(), bindings.cend());
    if (!s->bindings->create()) {
        *error = QStringLiteral("the binding set could not be created");
        return false;
    }

    QList<QRhiVertexInputBinding> inputBindings;
    QList<QRhiVertexInputAttribute> attributes;
    for (const auto &variable : vd.inputVariables()) {
        QRhiVertexInputAttribute::Format attribute;
        quint32 bytes = 0;
        if (!vertexFormat(variable.type, &attribute, &bytes)) {
            *error = QStringLiteral("vertex input %1: %2 is not laid out here")
                         .arg(QString::fromUtf8(variable.name), typeName(variable.type));
            return false;
        }
        attributes.append(QRhiVertexInputAttribute(int(inputBindings.size()), variable.location, attribute, 0));
        inputBindings.append(QRhiVertexInputBinding(bytes));
    }
    s->input.setBindings(inputBindings.cbegin(), inputBindings.cend());
    s->input.setAttributes(attributes.cbegin(), attributes.cend());
    return true;
}

// One pipeline created on `rhi` from the stages; the create alone timed. The pipeline is released at once.
QJsonObject timedCreate(QRhi *rhi, const Surroundings &s, const QShader &vertex, const QShader &fragment, int samples)
{
    RhiOwned<QRhiGraphicsPipeline> pipeline(rhi->newGraphicsPipeline());
    QList<QRhiGraphicsPipeline::TargetBlend> blends;
    for (int i = 0; i < s.colourOutputs; ++i) {
        QRhiGraphicsPipeline::TargetBlend blend;
        blend.enable = true;
        blend.srcColor = QRhiGraphicsPipeline::SrcAlpha;
        blend.dstColor = QRhiGraphicsPipeline::OneMinusSrcAlpha;
        blends.append(blend);
    }
    pipeline->setTargetBlends(blends.cbegin(), blends.cend());
    pipeline->setDepthTest(true);
    pipeline->setDepthWrite(true);
    pipeline->setDepthOp(QRhiGraphicsPipeline::LessOrEqual);
    pipeline->setSampleCount(samples);
    pipeline->setShaderStages({ { QRhiShaderStage::Vertex, vertex }, { QRhiShaderStage::Fragment, fragment } });
    pipeline->setVertexInputLayout(s.input);
    pipeline->setShaderResourceBindings(s.bindings);
    pipeline->setRenderPassDescriptor(s.renderPass);
    QElapsedTimer timer;
    timer.start();
    const bool ok = pipeline->create();
    const double ms = double(timer.nsecsElapsed()) / 1e6;
    QJsonObject step;
    step.insert(QStringLiteral("ms"), ms);
    step.insert(QStringLiteral("ok"), ok);
    return step;
}

QJsonArray variables(const QList<QShaderDescription::InOutVariable> &list)
{
    QJsonArray out;
    for (const auto &v : list) {
        QJsonObject o;
        o.insert(QStringLiteral("name"), QString::fromUtf8(v.name));
        o.insert(QStringLiteral("type"), typeName(v.type));
        o.insert(QStringLiteral("location"), v.location);
        o.insert(QStringLiteral("binding"), v.binding);
        out.append(o);
    }
    return out;
}

QJsonObject reflection(const QShader &shader)
{
    const QShaderDescription d = shader.description();
    QJsonObject o;
    o.insert(QStringLiteral("inputs"), variables(d.inputVariables()));
    o.insert(QStringLiteral("outputs"), variables(d.outputVariables()));
    o.insert(QStringLiteral("samplers"), variables(d.combinedImageSamplers()));
    QJsonArray blocks;
    for (const auto &b : d.uniformBlocks())
        blocks.append(QJsonObject{ { QStringLiteral("binding"), b.binding }, { QStringLiteral("size"), b.size } });
    o.insert(QStringLiteral("uniform_blocks"), blocks);
    QJsonArray storage;
    for (const auto &b : d.storageBlocks())
        storage.append(QJsonObject{ { QStringLiteral("binding"), b.binding }, { QStringLiteral("size"), b.knownSize } });
    o.insert(QStringLiteral("storage_blocks"), storage);
    QJsonArray spirv;
    for (const QShaderKey &key : shader.availableShaders()) {
        if (key.source() == QShader::SpirvShader)
            spirv.append(double(shader.shader(key).shader().size()));
    }
    o.insert(QStringLiteral("spirv_bytes"), spirv);
    return o;
}

} // namespace

QByteArray pipelinePrimeProbeJson(const QByteArray &vertexQsb, const QByteArray &fragmentQsb,
                                  const QByteArray &optionsJson)
{
    QJsonObject result;
    auto finish = [&](const QString &error) {
        if (!error.isEmpty())
            result.insert(QStringLiteral("error"), error);
        result.insert(QStringLiteral("ok"), error.isEmpty());
        return QJsonDocument(result).toJson(QJsonDocument::Compact);
    };
    const QJsonObject options = QJsonDocument::fromJson(optionsJson).object();
    const QRhiTexture::Format format = options.value(QStringLiteral("format")).toString() == QStringLiteral("rgba16f")
        ? QRhiTexture::RGBA16F
        : QRhiTexture::RGBA8;
    const int samples = qMax(1, options.value(QStringLiteral("samples")).toInt(4));
    quint32 salt = quint32(options.value(QStringLiteral("salt")).toDouble(0));
    if (salt == 0)
        salt = QRandomGenerator::system()->generate() | 1u;
    const quint32 saltA = salt;
    const quint32 saltB = salt + 1u; // the other parity: the other mantissa bit
    result.insert(QStringLiteral("salts"), QJsonArray{ double(saltA), double(saltB) });
    result.insert(QStringLiteral("format"), format == QRhiTexture::RGBA16F ? QStringLiteral("rgba16f")
                                                                          : QStringLiteral("rgba8"));
    result.insert(QStringLiteral("samples"), samples);

    const QShader vertex = QShader::fromSerialized(vertexQsb);
    const QShader fragment = QShader::fromSerialized(fragmentQsb);
    if (!vertex.isValid() || !fragment.isValid())
        return finish(QStringLiteral("a pack does not read as a QShader"));
    result.insert(QStringLiteral("vertex"), reflection(vertex));
    result.insert(QStringLiteral("fragment"), reflection(fragment));
    int modules = 0, floats = 0;
    const QShader vertexA = saltedShader(vertex, saltA, &modules, &floats);
    const QShader fragmentA = saltedShader(fragment, saltA, &modules, &floats);
    const QShader vertexB = saltedShader(vertex, saltB, &modules, &floats);
    const QShader fragmentB = saltedShader(fragment, saltB, &modules, &floats);
    result.insert(QStringLiteral("salted_modules"), modules);
    result.insert(QStringLiteral("salted_float_constants"), floats);
    if (modules < 4)
        return finish(QStringLiteral("a stage has no SPIR-V the salt could read"));

    QVulkanInstance *instance = processVulkanInstance();
    if (!instance)
        return finish(QStringLiteral("no process Vulkan instance (create it first)"));
    QString error;
#ifdef Q_OS_LINUX
    LinuxVulkanAdmission admission;
    if (!admitLinuxVulkanGraphics(&admission, &error))
        return finish(error);
    std::unique_ptr<VulkanDevice> device = VulkanDevice::create(admission, &error);
#else
    std::unique_ptr<VulkanDevice> device = VulkanDevice::create(&error);
#endif
    if (!device)
        return finish(QStringLiteral("no device: %1").arg(error));
    result.insert(QStringLiteral("device"), device->deviceName());
    result.insert(QStringLiteral("queues"), qint64(device->queues()));

    auto makeRhi = [&](quint32 queueIndex) -> std::unique_ptr<QRhi> {
        QRhiVulkanInitParams params;
        params.inst = instance;
        QRhiVulkanNativeHandles handles;
        handles.physDev = reinterpret_cast<VkPhysicalDevice>(quintptr(device->physicalDevice()));
        handles.dev = reinterpret_cast<VkDevice>(quintptr(device->device()));
        handles.gfxQueueFamilyIdx = device->family();
        handles.gfxQueueIdx = queueIndex;
        handles.vmemAllocator = nullptr;
        return std::unique_ptr<QRhi>(QRhi::create(QRhi::Vulkan, &params, {}, &handles));
    };
    QJsonArray steps;
    {
        std::unique_ptr<QRhi> job = makeRhi(device->queues() > 1 ? 1u : 0u);
        std::unique_ptr<QRhi> window = makeRhi(0u);
        if (!job || !window) {
            job.reset();
            window.reset();
            device->destroy();
            return finish(QStringLiteral("QRhi::create(Vulkan) on the probe's device failed"));
        }
        Surroundings onJob, onWindow;
        if (!buildSurroundings(job.get(), vertex, fragment, format, samples, &onJob, &error)
            || !buildSurroundings(window.get(), vertex, fragment, format, samples, &onWindow, &error)) {
            onJob.release();
            onWindow.release();
            job.reset();
            window.reset();
            device->destroy();
            return finish(error);
        }
        result.insert(QStringLiteral("colour_outputs"), onJob.colourOutputs);
        auto step = [&](const QString &name, QRhi *rhi, const Surroundings &s, const QShader &v, const QShader &f) {
            QJsonObject o = timedCreate(rhi, s, v, f, samples);
            o.insert(QStringLiteral("step"), name);
            steps.append(o);
        };
        step(QStringLiteral("cold_a_on_job"), job.get(), onJob, vertexA, fragmentA);
        step(QStringLiteral("a_on_window"), window.get(), onWindow, vertexA, fragmentA);
        step(QStringLiteral("cold_b_on_window"), window.get(), onWindow, vertexB, fragmentB);
        step(QStringLiteral("b_on_job"), job.get(), onJob, vertexB, fragmentB);
        step(QStringLiteral("a_on_job_again"), job.get(), onJob, vertexA, fragmentA);
        step(QStringLiteral("unsalted_on_window"), window.get(), onWindow, vertex, fragment);
        onJob.release();
        onWindow.release();
    }
    result.insert(QStringLiteral("steps"), steps);
    const QStringList destroyed = device->destroy();
    result.insert(QStringLiteral("device_destroy"), QJsonArray::fromStringList(destroyed));
    return finish({});
}

// ------------------------------------------------------------------------------------------------- rung 2 (ABI 59)

namespace {

// The binding's data: QRhiShaderResourceBinding holds one Data and nothing else, and Qt gives no public reader of the
// dynamic-offset flag (serializedLayoutDescription leaves it out; Vulkan's descriptor type depends on it).
static_assert(std::is_standard_layout_v<QRhiShaderResourceBinding>);
static_assert(sizeof(QRhiShaderResourceBinding) == sizeof(QRhiShaderResourceBinding::Data));
const QRhiShaderResourceBinding::Data &bindingData(const QRhiShaderResourceBinding &binding)
{
    return *reinterpret_cast<const QRhiShaderResourceBinding::Data *>(&binding);
}

bool recipeBindings(const QRhiShaderResourceBindings *set, PrimeRecipe *recipe)
{
    if (!set) {
        recipe->why = QStringLiteral("no binding set");
        return false;
    }
    for (auto it = set->cbeginBindings(); it != set->cendBindings(); ++it) {
        const QRhiShaderResourceBinding::Data &d = bindingData(*it);
        PrimeBinding b;
        b.binding = d.binding;
        b.stages = quint32(d.stage.toInt());
        b.type = int(d.type);
        b.count = d.arraySize();
        if (d.type == QRhiShaderResourceBinding::UniformBuffer) {
            b.dynamicOffset = d.u.ubuf.hasDynamicOffset;
            b.size = d.u.ubuf.maybeSize;
        }
        if (b.count < 1 || b.count > QRhiShaderResourceBinding::Data::MAX_TEX_SAMPLER_ARRAY_SIZE) {
            recipe->why = QStringLiteral("binding %1: an array of %2").arg(b.binding).arg(b.count);
            return false;
        }
        recipe->bindings.append(b);
    }
    return true;
}

// VkFormat (the serialized render pass's) to the texture format Qt maps to it; false for one the twin does not make.
bool textureFormat(quint32 vk, QRhiTexture::Format *format, bool *srgb)
{
    *srgb = false;
    switch (vk) {
    case VK_FORMAT_R8G8B8A8_SRGB: *srgb = true; Q_FALLTHROUGH();
    case VK_FORMAT_R8G8B8A8_UNORM: *format = QRhiTexture::RGBA8; return true;
    case VK_FORMAT_B8G8R8A8_SRGB: *srgb = true; Q_FALLTHROUGH();
    case VK_FORMAT_B8G8R8A8_UNORM: *format = QRhiTexture::BGRA8; return true;
    case VK_FORMAT_R8_SRGB: *srgb = true; Q_FALLTHROUGH();
    case VK_FORMAT_R8_UNORM: *format = QRhiTexture::R8; return true;
    case VK_FORMAT_R8G8_SRGB: *srgb = true; Q_FALLTHROUGH();
    case VK_FORMAT_R8G8_UNORM: *format = QRhiTexture::RG8; return true;
    case VK_FORMAT_R16_UNORM: *format = QRhiTexture::R16; return true;
    case VK_FORMAT_R16G16_UNORM: *format = QRhiTexture::RG16; return true;
    case VK_FORMAT_R16G16B16A16_SFLOAT: *format = QRhiTexture::RGBA16F; return true;
    case VK_FORMAT_R32G32B32A32_SFLOAT: *format = QRhiTexture::RGBA32F; return true;
    case VK_FORMAT_R16_SFLOAT: *format = QRhiTexture::R16F; return true;
    case VK_FORMAT_R32_SFLOAT: *format = QRhiTexture::R32F; return true;
    case VK_FORMAT_A2B10G10R10_UNORM_PACK32: *format = QRhiTexture::RGB10A2; return true;
    case VK_FORMAT_R8_SINT: *format = QRhiTexture::R8SI; return true;
    case VK_FORMAT_R32_SINT: *format = QRhiTexture::R32SI; return true;
    case VK_FORMAT_R32G32_SINT: *format = QRhiTexture::RG32SI; return true;
    case VK_FORMAT_R32G32B32A32_SINT: *format = QRhiTexture::RGBA32SI; return true;
    case VK_FORMAT_R8_UINT: *format = QRhiTexture::R8UI; return true;
    case VK_FORMAT_R32_UINT: *format = QRhiTexture::R32UI; return true;
    case VK_FORMAT_R32G32_UINT: *format = QRhiTexture::RG32UI; return true;
    case VK_FORMAT_R32G32B32A32_UINT: *format = QRhiTexture::RGBA32UI; return true;
    case VK_FORMAT_D16_UNORM: *format = QRhiTexture::D16; return true;
    case VK_FORMAT_X8_D24_UNORM_PACK32: *format = QRhiTexture::D24; return true;
    case VK_FORMAT_D24_UNORM_S8_UINT: *format = QRhiTexture::D24S8; return true;
    case VK_FORMAT_D32_SFLOAT: *format = QRhiTexture::D32F; return true;
    case VK_FORMAT_D32_SFLOAT_S8_UINT: *format = QRhiTexture::D32FS8; return true;
    default: return false;
    }
}

QByteArray wordsKey(const QList<quint32> &words)
{
    return QByteArray(reinterpret_cast<const char *>(words.constData()), words.size() * qsizetype(sizeof(quint32)));
}

constexpr int kMaxTwins = 64;            // render pass twins and binding sets kept; past it the cache starts again
constexpr quint32 kStandInUniformBytes = 65536;
constexpr quint32 kStandInStorageBytes = 256;

} // namespace

PrimeRecipe primeRecipe(const QRhiGraphicsPipeline *p)
{
    PrimeRecipe r;
    r.flags = p->flags();
    r.topology = p->topology();
    r.cullMode = p->cullMode();
    r.frontFace = p->frontFace();
    for (auto it = p->cbeginTargetBlends(); it != p->cendTargetBlends(); ++it)
        r.blends.append(*it);
    r.depthTest = p->hasDepthTest();
    r.depthWrite = p->hasDepthWrite();
    r.depthClamp = p->hasDepthClamp();
    r.depthOp = p->depthOp();
    r.stencilTest = p->hasStencilTest();
    r.stencilFront = p->stencilFront();
    r.stencilBack = p->stencilBack();
    r.stencilReadMask = p->stencilReadMask();
    r.stencilWriteMask = p->stencilWriteMask();
    r.sampleCount = p->sampleCount();
    r.lineWidth = p->lineWidth();
    r.depthBias = p->depthBias();
    r.slopeScaledDepthBias = p->slopeScaledDepthBias();
    r.patchControlPointCount = p->patchControlPointCount();
    r.polygonMode = p->polygonMode();
    for (auto it = p->cbeginShaderStages(); it != p->cendShaderStages(); ++it)
        r.stages.append(*it);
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
    for (const QRhiShaderStage &stage : std::as_const(r.stages))
        r.key = qHash(stage.shader(), r.key);
    r.usable = true;
    return r;
}

PrimeRecipe primeRecipe(const QRhiComputePipeline *p)
{
    PrimeRecipe r;
    r.compute = true;
    r.computeFlags = p->flags();
    r.computeStage = p->shaderStage();
    if (!recipeBindings(p->shaderResourceBindings(), &r))
        return r;
    r.key = qHash(r.computeStage.shader());
    r.usable = true;
    return r;
}

PrimeBatch::PrimeBatch(QList<PrimeRecipe> recipes, std::shared_ptr<JobNotifier> notifier,
                       std::shared_ptr<PrimeProgress> progress)
    : m_recipes(std::move(recipes)),
      m_states(new QAtomicInteger<int>[size_t(qMax<qsizetype>(1, m_recipes.size()))]),
      m_ns(new qint64[size_t(qMax<qsizetype>(1, m_recipes.size()))]()),
      m_notifier(std::move(notifier)),
      m_progress(std::move(progress))
{
    for (qsizetype i = 0; i < m_recipes.size(); ++i) {
        const bool usable = m_recipes.at(i).usable;
        m_usable += usable ? 1 : 0;
        m_states[i].storeRelaxed(int(usable ? PrimeState::Pending : PrimeState::Skipped));
    }
    if (m_progress)
        m_progress->unfinished.fetchAndAddOrdered(int(m_usable));
}

PrimeBatch::~PrimeBatch()
{
    abandonRest();                            // a batch never submitted, or one whose owner did not release it
}

qsizetype PrimeBatch::takeNext(const QList<size_t> &compiling)
{
    if (released())
        return -1;
    while (m_next < m_recipes.size() && state(m_next) != PrimeState::Pending)
        ++m_next;                             // a unit never becomes Pending again
    for (qsizetype unit = m_next; unit < m_recipes.size(); ++unit) {
        const size_t key = m_recipes.at(unit).key;
        if (key != 0 && compiling.contains(key))
            continue;                         // its shaders compile elsewhere now: taken once that ended
        if (m_states[unit].testAndSetOrdered(int(PrimeState::Pending), int(PrimeState::Running))) {
            if (m_progress)
                m_progress->edges.fetchAndAddOrdered(1);
            return unit;
        }
    }
    return -1;
}

bool PrimeBatch::hasPending() const
{
    if (released())
        return false;
    for (qsizetype unit = m_next; unit < m_recipes.size(); ++unit) {
        if (state(unit) == PrimeState::Pending)
            return true;
    }
    return false;
}

void PrimeBatch::finish(qsizetype unit, PrimeState state, qint64 ns)
{
    m_ns[unit] = ns;                          // before the state's edge (the render thread reads it after)
    m_states[unit].fetchAndStoreOrdered(int(state));
    if (m_progress) {
        m_progress->edges.fetchAndAddOrdered(1);
        m_progress->unfinished.fetchAndAddOrdered(-1);
    }
    // The render thread named this unit before its last look at the state: it asks for no frame of its own while it
    // waits, so this end asks for its next record (the item's queued update; nothing once the item is gone).
    if (m_awaited.testAndSetOrdered(int(unit), -1) && m_notifier && !released())
        m_notifier->jobFinished();
}

void PrimeBatch::abandonRest()
{
    for (qsizetype unit = 0; unit < m_recipes.size(); ++unit)
        claim(unit);
}

bool PrimeBatch::claim(qsizetype unit)
{
    if (!m_states[unit].testAndSetOrdered(int(PrimeState::Pending), int(PrimeState::Abandoned)))
        return false;
    if (m_progress)
        m_progress->unfinished.fetchAndAddOrdered(-1);
    return true;
}

void PrimeBatch::release()
{
    m_released.storeRelease(1);
    abandonRest();
}

PrimeWorkshop::~PrimeWorkshop()
{
    clearSets();
    clearPasses();
    while (!m_standIns.isEmpty())
        delete m_standIns.takeLast();
}

void PrimeWorkshop::clearPasses()
{
    for (auto it = m_passes.begin(); it != m_passes.end(); ++it) {
        while (!it->owned.isEmpty())
            delete it->owned.takeLast();
    }
    m_passes.clear();
}

void PrimeWorkshop::clearSets()
{
    for (auto it = m_sets.begin(); it != m_sets.end(); ++it)
        delete it.value();
    m_sets.clear();
}

bool PrimeWorkshop::standIns(QString *error)
{
    if (m_sampler)
        return true;
    auto own = [this](auto *resource) {
        m_standIns.append(resource);
        return resource;
    };
    m_uniform = own(m_rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, kStandInUniformBytes));
    m_storage = own(m_rhi->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::StorageBuffer, kStandInStorageBytes));
    m_sampled = own(m_rhi->newTexture(QRhiTexture::RGBA8, QSize(1, 1)));
    m_image = own(m_rhi->newTexture(QRhiTexture::RGBA8, QSize(1, 1), 1, QRhiTexture::UsedWithLoadStore));
    QRhiSampler *sampler = own(m_rhi->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::None,
                                                 QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
    m_uniform->setName(QByteArrayLiteral("srpss core prime stand-in uniform"));
    m_storage->setName(QByteArrayLiteral("srpss core prime stand-in storage"));
    m_sampled->setName(QByteArrayLiteral("srpss core prime stand-in texture"));
    m_image->setName(QByteArrayLiteral("srpss core prime stand-in image"));
    if (!m_uniform->create() || !m_storage->create() || !m_sampled->create() || !m_image->create()
        || !sampler->create()) {
        while (!m_standIns.isEmpty())
            delete m_standIns.takeLast();
        m_uniform = m_storage = nullptr;
        m_sampled = m_image = nullptr;
        *error = QStringLiteral("the prime's stand-ins could not be created");
        return false;
    }
    m_sampler = sampler;
    return true;
}

QRhiRenderPassDescriptor *PrimeWorkshop::renderPass(const QList<quint32> &format, bool *skipped, QString *error)
{
    const QByteArray key = wordsKey(format);
    const auto found = m_passes.constFind(key);
    if (found != m_passes.cend())
        return found->renderPass;
    *skipped = true;                          // until the twin is made alike
    const auto refused = m_refusedPasses.constFind(key);
    if (refused != m_refusedPasses.cend()) {
        *error = refused.value();
        return nullptr;
    }
    const auto refuse = [this, &key, error](const QString &why) -> QRhiRenderPassDescriptor * {
        if (m_refusedPasses.size() >= kMaxTwins)
            m_refusedPasses.clear();
        m_refusedPasses.insert(key, why);
        *error = why;
        return nullptr;
    };
    // Qt's serialized form (QVkRenderPassDescriptor::updateSerializedFormat): seven counts and flags, then per colour
    // attachment its index and eight words (format, samples, load, store, stencil load, stencil store, initial and
    // final layout), the depth-stencil's likewise, then the resolves' (an unused one's index VK_ATTACHMENT_UNUSED).
    if (format.size() < 7)
        return refuse(QStringLiteral("the render pass's serialized form is short"));
    const quint32 colours = format[1], resolves = format[2];
    const bool depth = format[3] != 0;
    if (format[4] || format[5] || format[6])
        return refuse(QStringLiteral("a depth resolve, shading-rate map or multiview render pass"));
    if (colours > 8 || resolves != colours
        || format.size() != 7 + 9 * qsizetype(colours + resolves + (depth ? 1 : 0)))
        return refuse(QStringLiteral("the render pass's serialized form does not read"));
    const auto entry = [&format](qsizetype index, int word) { return format[7 + 9 * index + 1 + word]; };
    const auto index = [&format](qsizetype index) { return format[7 + 9 * index]; };
    const auto flagsOf = [](bool srgb) {
        return srgb ? QRhiTexture::Flags(QRhiTexture::RenderTarget | QRhiTexture::sRGB)
                    : QRhiTexture::Flags(QRhiTexture::RenderTarget);
    };
    Pass pass;
    auto own = [&pass](auto *resource) {
        pass.owned.append(resource);
        return resource;
    };
    const QSize size(16, 16);
    QString why;
    QList<QRhiColorAttachment> attachments;
    QRhiTextureRenderTargetDescription description;
    QRhiTextureRenderTarget::Flags targetFlags;
    for (quint32 c = 0; c < colours && why.isEmpty(); ++c) {
        QRhiTexture::Format f;
        bool srgb = false;
        if (!textureFormat(entry(c, 0), &f, &srgb)) {
            why = QStringLiteral("colour attachment %1: VkFormat %2").arg(c).arg(entry(c, 0));
            break;
        }
        if (entry(c, 2) == VK_ATTACHMENT_LOAD_OP_LOAD)
            targetFlags |= QRhiTextureRenderTarget::PreserveColorContents;
        QRhiTexture *colour = own(m_rhi->newTexture(f, size, int(entry(c, 1)), flagsOf(srgb)));
        if (!createTexture(colour)) {         // a multisampled one without sampler state (gl_sampler_state.h)
            why = QStringLiteral("colour attachment %1 could not be created").arg(c);
            break;
        }
        QRhiColorAttachment attachment(colour);
        const qsizetype resolve = qsizetype(colours) + (depth ? 1 : 0) + c;
        if (index(resolve) != VK_ATTACHMENT_UNUSED) {
            if (!textureFormat(entry(resolve, 0), &f, &srgb)) {
                why = QStringLiteral("resolve attachment %1: VkFormat %2").arg(c).arg(entry(resolve, 0));
                break;
            }
            QRhiTexture *resolved = own(m_rhi->newTexture(f, size, 1, flagsOf(srgb)));
            if (!createTexture(resolved)) {
                why = QStringLiteral("resolve attachment %1 could not be created").arg(c);
                break;
            }
            attachment.setResolveTexture(resolved);
        }
        attachments.append(attachment);
    }
    if (why.isEmpty() && depth) {
        QRhiTexture::Format f;
        bool srgb = false;
        if (!textureFormat(entry(colours, 0), &f, &srgb)) {
            why = QStringLiteral("the depth attachment's VkFormat %1").arg(entry(colours, 0));
        } else {
            QRhiTexture *depthTexture = own(m_rhi->newTexture(f, size, int(entry(colours, 1)),
                                                              QRhiTexture::RenderTarget));
            if (!createTexture(depthTexture))
                why = QStringLiteral("the depth attachment could not be created");
            description.setDepthTexture(depthTexture);
            if (entry(colours, 2) == VK_ATTACHMENT_LOAD_OP_LOAD)
                targetFlags |= QRhiTextureRenderTarget::PreserveDepthStencilContents;
            if (entry(colours, 3) != VK_ATTACHMENT_STORE_OP_STORE)
                targetFlags |= QRhiTextureRenderTarget::DoNotStoreDepthStencilContents;
        }
    }
    bool made = why.isEmpty();                // every attachment created where it was made
    if (made) {
        description.setColorAttachments(attachments.cbegin(), attachments.cend());
        QRhiTextureRenderTarget *target = own(m_rhi->newTextureRenderTarget(description, targetFlags));
        pass.renderPass = own(target->newCompatibleRenderPassDescriptor());
        target->setRenderPassDescriptor(pass.renderPass);
        made = target->create();
        const QVector<quint32> twin = pass.renderPass->serializedFormat();
        if (made && !(twin.size() == format.size() && std::equal(twin.cbegin(), twin.cend(), format.cbegin()))) {
            why = QStringLiteral("the render pass twin's serialized form differs");
            made = false;
        }
    }
    if (!made) {
        while (!pass.owned.isEmpty())
            delete pass.owned.takeLast();
        return refuse(why.isEmpty() ? QStringLiteral("the render pass twin's attachments could not be created") : why);
    }
    if (m_passes.size() >= kMaxTwins)
        clearPasses();                        // no twin pipeline outlives its prime: nothing names them
    *skipped = false;
    return m_passes.insert(key, pass)->renderPass;
}

QRhiShaderResourceBindings *PrimeWorkshop::bindingSet(const QList<PrimeBinding> &bindings, bool *skipped,
                                                      QString *error)
{
    QList<quint32> words;
    for (const PrimeBinding &b : bindings) {
        words << quint32(b.binding) << b.stages << quint32(b.type) << quint32(b.count) << quint32(b.dynamicOffset)
              << b.size;
    }
    const QByteArray key = wordsKey(words);
    if (QRhiShaderResourceBindings *found = m_sets.value(key))
        return found;
    using B = QRhiShaderResourceBinding;
    QList<B> list;
    // An array's entries, kept while the set is made (the binding copies them).
    QList<QList<B::TextureAndSampler>> arrays;
    QList<QList<QRhiTexture *>> textureArrays;
    for (const PrimeBinding &b : bindings) {
        const B::StageFlags stages = B::StageFlags::fromInt(int(b.stages));
        const quint32 bytes = b.size ? qMin(b.size, kStandInUniformBytes) : 256u;
        switch (B::Type(b.type)) {
        case B::UniformBuffer:
            list.append(b.dynamicOffset ? B::uniformBufferWithDynamicOffset(b.binding, stages, m_uniform, bytes)
                                        : B::uniformBuffer(b.binding, stages, m_uniform, 0, bytes));
            break;
        case B::SampledTexture:
            if (b.count == 1) {
                list.append(B::sampledTexture(b.binding, stages, m_sampled, m_sampler));
            } else {
                arrays.append(QList<B::TextureAndSampler>(b.count, B::TextureAndSampler{ m_sampled, m_sampler }));
                list.append(B::sampledTextures(b.binding, stages, b.count, arrays.last().constData()));
            }
            break;
        case B::Texture:
            if (b.count == 1) {
                list.append(B::texture(b.binding, stages, m_sampled));
            } else {
                textureArrays.append(QList<QRhiTexture *>(b.count, m_sampled));
                list.append(B::textures(b.binding, stages, b.count, textureArrays.last().data()));
            }
            break;
        case B::Sampler: list.append(B::sampler(b.binding, stages, m_sampler)); break;
        case B::ImageLoad: list.append(B::imageLoad(b.binding, stages, m_image, 0)); break;
        case B::ImageStore: list.append(B::imageStore(b.binding, stages, m_image, 0)); break;
        case B::ImageLoadStore: list.append(B::imageLoadStore(b.binding, stages, m_image, 0)); break;
        case B::BufferLoad: list.append(B::bufferLoad(b.binding, stages, m_storage)); break;
        case B::BufferStore: list.append(B::bufferStore(b.binding, stages, m_storage)); break;
        case B::BufferLoadStore: list.append(B::bufferLoadStore(b.binding, stages, m_storage)); break;
        default:
            *skipped = true;
            *error = QStringLiteral("binding %1: type %2 has no stand-in").arg(b.binding).arg(b.type);
            return nullptr;
        }
    }
    RhiOwned<QRhiShaderResourceBindings> set(m_rhi->newShaderResourceBindings());
    set->setBindings(list.cbegin(), list.cend());
    if (!set->create()) {
        *skipped = true;
        *error = QStringLiteral("the binding set twin could not be created");
        return nullptr;
    }
    if (m_sets.size() >= kMaxTwins)
        clearSets();
    return *m_sets.insert(key, set.release());
}

bool PrimeWorkshop::prime(const PrimeRecipe &recipe, bool *skipped, QString *error)
{
    *skipped = true;
    if (!recipe.usable) {
        *error = recipe.why;
        return false;
    }
    if (!standIns(error))
        return false;
    QRhiShaderResourceBindings *set = bindingSet(recipe.bindings, skipped, error);
    if (!set)
        return false;
    if (recipe.compute) {
        RhiOwned<QRhiComputePipeline> pipeline(m_rhi->newComputePipeline());
        pipeline->setFlags(recipe.computeFlags);
        pipeline->setShaderStage(recipe.computeStage);
        pipeline->setShaderResourceBindings(set);
        *skipped = false;
        if (!pipeline->create()) {
            *error = QStringLiteral("the compute twin's create failed");
            return false;
        }
        return true;                          // released here: the driver's cache keeps the compile
    }
    QRhiRenderPassDescriptor *pass = renderPass(recipe.renderPass, skipped, error);
    if (!pass)
        return false;
    RhiOwned<QRhiGraphicsPipeline> pipeline(m_rhi->newGraphicsPipeline());
    pipeline->setFlags(recipe.flags);
    pipeline->setTopology(recipe.topology);
    pipeline->setCullMode(recipe.cullMode);
    pipeline->setFrontFace(recipe.frontFace);
    pipeline->setTargetBlends(recipe.blends.cbegin(), recipe.blends.cend());
    pipeline->setDepthTest(recipe.depthTest);
    pipeline->setDepthWrite(recipe.depthWrite);
    pipeline->setDepthClamp(recipe.depthClamp);
    pipeline->setDepthOp(recipe.depthOp);
    pipeline->setStencilTest(recipe.stencilTest);
    pipeline->setStencilFront(recipe.stencilFront);
    pipeline->setStencilBack(recipe.stencilBack);
    pipeline->setStencilReadMask(recipe.stencilReadMask);
    pipeline->setStencilWriteMask(recipe.stencilWriteMask);
    pipeline->setSampleCount(recipe.sampleCount);
    pipeline->setLineWidth(recipe.lineWidth);
    pipeline->setDepthBias(recipe.depthBias);
    pipeline->setSlopeScaledDepthBias(recipe.slopeScaledDepthBias);
    pipeline->setPatchControlPointCount(recipe.patchControlPointCount);
    pipeline->setPolygonMode(recipe.polygonMode);
    pipeline->setShaderStages(recipe.stages.cbegin(), recipe.stages.cend());
    pipeline->setVertexInputLayout(recipe.input);
    pipeline->setShaderResourceBindings(set);
    pipeline->setRenderPassDescriptor(pass);
    *skipped = false;
    if (!pipeline->create()) {
        *error = QStringLiteral("the graphics twin's create failed");
        return false;
    }
    return true;                              // released here: the driver's cache keeps the compile
}

} // namespace srpss_core
