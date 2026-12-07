#include "pipeline_prime.h"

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
        if (!texture->create()) {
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
    std::unique_ptr<QRhiGraphicsPipeline> pipeline(rhi->newGraphicsPipeline());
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

} // namespace srpss_core
